/********************************************************************************/
/*  Parallel DOF map for FVM_PDESolver (Open TCAD reimplementation).            */
/*                                                                              */
/*  The open source release shipped only the serial map. This one follows the   */
/*  layout the solvers expect (see ddm1.cc and mix_solver.cc):                  */
/*   - each processor owns a contiguous block of node dofs, ordered as the      */
/*     regions' on_processor nodes; local_offset of an owned node indexes both  */
/*     the owned part of the global vector and the local (ghosted) vector       */
/*   - ghost nodes follow in the local vector, their global offsets taken from  */
/*     the owning processor                                                     */
/*   - boundary condition and extra dofs live on the last processor:            */
/*     array_offset indexes its owned array, local_offset the local vector      */
/********************************************************************************/


#include <numeric>
#include <map>

#include "boundary_info.h"
#include "fvm_pde_solver.h"
#include "parallel.h"



void FVM_PDESolver::set_parallel_dof_map()
{
  const bool is_last = Genius::is_last_processor();

  // set all the global/local offset to invalid_uint
  for(unsigned int n=0; n<_system.n_regions(); ++n)
  {
    SimulationRegion * region = _system.region(n);
    SimulationRegion::local_node_iterator it = region->on_local_nodes_begin();
    SimulationRegion::local_node_iterator it_end = region->on_local_nodes_end();
    for(; it!=it_end; ++it)
    {
      (*it)->set_local_offset(invalid_uint);
      (*it)->set_global_offset(invalid_uint);
    }
  }

  // owned node dofs: a contiguous local block
  unsigned int n_local_node_dofs = 0;
  for(unsigned int n=0; n<_system.n_regions(); ++n)
  {
    SimulationRegion * region = _system.region(n);
    const unsigned int region_node_dofs = this->node_dofs( region );
    SimulationRegion::processor_node_iterator it = region->on_processor_nodes_begin();
    SimulationRegion::processor_node_iterator it_end = region->on_processor_nodes_end();
    for(; it!=it_end; ++it)
    {
      (*it)->set_local_offset(n_local_node_dofs);
      n_local_node_dofs += region_node_dofs;
    }
  }

  std::vector<int> block_size(1, static_cast<int>(n_local_node_dofs));
  Parallel::allgather(block_size);
  genius_assert( block_size.size() == Genius::n_processors() );
  n_global_node_dofs = std::accumulate(block_size.begin(), block_size.end(), 0);
  global_offset = std::accumulate(block_size.begin(), block_size.begin()+Genius::processor_id(), 0);

  local_index_array.clear();
  global_index_array.clear();
  for(unsigned int i=0; i<n_local_node_dofs; ++i)
  {
    local_index_array.push_back(i);
    global_index_array.push_back(global_offset + i);
  }

  // global offsets: owned nodes directly, ghost nodes from their owner
  for(unsigned int n=0; n<_system.n_regions(); ++n)
  {
    SimulationRegion * region = _system.region(n);
    const unsigned int region_node_dofs = this->node_dofs( region );

    std::map<unsigned int, unsigned int> owned_offsets;
    SimulationRegion::processor_node_iterator it = region->on_processor_nodes_begin();
    SimulationRegion::processor_node_iterator it_end = region->on_processor_nodes_end();
    for(; it!=it_end; ++it)
    {
      FVM_Node * fvm_node = (*it);
      fvm_node->set_global_offset(global_offset + fvm_node->local_offset());
      owned_offsets.insert(std::make_pair(fvm_node->root_node()->id(), fvm_node->global_offset()));
    }
    Parallel::allgather(owned_offsets);

    SimulationRegion::local_node_iterator lit = region->on_local_nodes_begin();
    SimulationRegion::local_node_iterator lit_end = region->on_local_nodes_end();
    for(; lit!=lit_end; ++lit)
    {
      FVM_Node * fvm_node = (*lit);
      if( fvm_node->on_processor() ) continue;
      std::map<unsigned int, unsigned int>::const_iterator g = owned_offsets.find(fvm_node->root_node()->id());
      genius_assert( g != owned_offsets.end() );
      const unsigned int l_off = local_index_array.size();
      fvm_node->set_global_offset(g->second);
      fvm_node->set_local_offset(l_off);
      for(unsigned int i=0; i<region_node_dofs; ++i)
      {
        local_index_array.push_back(l_off + i);
        global_index_array.push_back(g->second + i);
      }
    }
  }

  // boundary condition dofs: owned by the last processor, scattered to all
  n_global_bc_dofs = 0;
  if(_system.get_bcs()!=NULL)
  {
    for(unsigned int n=0; n<_system.get_bcs()->n_bcs(); ++n )
    {
      BoundaryCondition * bc = _system.get_bcs()->get_bc(n);
      const unsigned int bc_dofs = this->bc_dofs( bc );
      if( bc_dofs > 0 )
      {
        bc->set_global_offset( n_global_node_dofs + n_global_bc_dofs );
        bc->set_local_offset ( local_index_array.size() );
        bc->set_array_offset ( is_last ? n_local_node_dofs + n_global_bc_dofs : invalid_uint );
        for(unsigned int i=0; i<bc_dofs; ++i)
        {
          global_index_array.push_back(n_global_node_dofs + n_global_bc_dofs + i);
          local_index_array.push_back (local_index_array.size());
        }
        n_global_bc_dofs += bc_dofs;
      }
      else
      {
        bc->set_global_offset( invalid_uint );
        bc->set_local_offset( invalid_uint );
        bc->set_array_offset( invalid_uint );
      }
    }
  }

  // extra dofs (circuit), also on the last processor
  const unsigned int n_extra_dofs = this->extra_dofs();
  n_global_dofs = n_global_node_dofs + n_global_bc_dofs + n_extra_dofs;
  n_local_dofs  = is_last ? n_local_node_dofs + n_global_bc_dofs + n_extra_dofs : n_local_node_dofs;
  for(unsigned int i=0; i<n_extra_dofs; ++i )
  {
    local_index_array.push_back(local_index_array.size());
    global_index_array.push_back(n_global_dofs - n_extra_dofs + i);
  }

  // nonzero pattern (an estimate: the matrix tolerates new nonzeros)
  n_nz.assign(n_local_dofs, 0);
  n_oz.assign(n_local_dofs, 0);
  for(unsigned int n=0; n<_system.n_regions(); ++n)
  {
    const SimulationRegion * region = _system.region(n);
    const unsigned int local_node_dofs = this->node_dofs( region );
    SimulationRegion::const_processor_node_iterator it = region->on_processor_nodes_begin();
    SimulationRegion::const_processor_node_iterator it_end = region->on_processor_nodes_end();
    for(; it!=it_end; ++it)
    {
      const FVM_Node * fvm_node = *it;
      const unsigned int local_offset = fvm_node->local_offset();

      std::vector<std::pair<unsigned int, unsigned int> > v_nodes, v_off_nodes;
      fvm_node->PDE_node_pattern(v_nodes, this->all_neighbor_elements_involved(region));
      fvm_node->PDE_off_processor_node_pattern(v_off_nodes, this->all_neighbor_elements_involved(region));
      unsigned int node_dofs = 0, off_dofs = 0;
      for(unsigned int k=0; k<v_nodes.size(); ++k)
        node_dofs += v_nodes[k].second * this->node_dofs(_system.region(v_nodes[k].first));
      for(unsigned int k=0; k<v_off_nodes.size(); ++k)
        off_dofs += v_off_nodes[k].second * this->node_dofs(_system.region(v_off_nodes[k].first));
      off_dofs = std::min(off_dofs, node_dofs);

      unsigned int bc_dofs = 0;
      if( fvm_node->boundary_id()!=BoundaryInfo::invalid_id )
      {
        unsigned int bc_index = _system.get_bcs()->get_bc_index_by_bd_id(fvm_node->boundary_id());
        const BoundaryCondition * bc = _system.get_bcs()->get_bc(bc_index);
        bc_dofs = this->bc_dofs( bc );
        if( bc->is_inter_connect_bc() )
          bc_dofs += this->bc_dofs( bc->inter_connect_hub() );
      }

      for(unsigned int i=0; i<local_node_dofs; ++i)
      {
        n_nz[local_offset + i] = node_dofs - off_dofs + (is_last ? bc_dofs : 0);
        n_oz[local_offset + i] = off_dofs + (is_last ? 0 : bc_dofs);
      }
    }
  }

  // rows of the boundary condition equations (last processor)
  if(_system.get_bcs()!=NULL)
  {
    for(unsigned int b=0; b<_system.get_bcs()->n_bcs(); ++b )
    {
      const BoundaryCondition * bc = _system.get_bcs()->get_bc(b);
      if( bc->global_offset() == invalid_uint ) continue;
      const unsigned int bc_dofs = this->bc_dofs( bc );
      const unsigned int bc_bandwidth = this->bc_bandwidth( bc );

      std::vector<const BoundaryCondition *> bcs;
      if( !bc->is_inter_connect_hub() ) bcs.push_back(bc);
      else bcs.insert(bcs.end(), bc->inter_connect().begin(), bc->inter_connect().end());

      // on every processor: the dofs its owned boundary nodes bring to this row
      unsigned int on_dofs = 0;
      for(unsigned int k=0; k<bcs.size(); ++k)
      {
        const std::vector<const Node *> & nodes = bcs[k]->nodes();
        for(unsigned int m=0; m<nodes.size(); ++m)
          if( nodes[m]->processor_id() == Genius::processor_id() )
            on_dofs += (bcs[k]->n_node_neighbors(nodes[m]) + 1) * this->bc_node_dofs( bcs[k] );
      }
      unsigned int total = on_dofs;
      Parallel::sum(total);

      if( is_last )
        for(unsigned int i=0; i<bc_dofs; ++i)
        {
          n_nz[bc->array_offset() + i] = on_dofs + bc_bandwidth;
          n_oz[bc->array_offset() + i] = total - on_dofs;
        }
    }
  }

  // extra dofs
  this->set_extra_matrix_nonzero_pattern();

  // PETSc rejects d_nnz > local columns and o_nnz > off-processor columns
  const PetscInt max_d = n_local_dofs, max_o = n_global_dofs - n_local_dofs;
  for(unsigned int k=0; k<n_nz.size(); ++k)
  {
    n_nz[k] = std::min(n_nz[k], max_d);
    n_oz[k] = std::min(n_oz[k], max_o);
  }
}
