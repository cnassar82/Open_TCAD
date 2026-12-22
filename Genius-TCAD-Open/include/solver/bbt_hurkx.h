#ifndef __bbt_hurkx_h__
#define __bbt_hurkx_h__

/**
 * Hurkx factor of the local band-to-band tunneling rate (Hurkx et al., IEEE TED 39, 331 (1992)):
 *   D = (nie^2 - p n) / ((n + nie) (p + nie))
 * 1 in a reverse biased (depleted) junction, 0 in equilibrium, negative (tunneling recombination)
 * in forward bias. n and p are the classical-equivalent densities: the density-gradient solver
 * passes n exp(Ln/kT), p exp(Lp/kT), whose product is nie^2 in equilibrium.
 */
template <typename T>
inline T bbt_hurkx_factor(const T & p, const T & n, const T & nie)
{
  return (nie*nie - p*n)/((n + nie)*(p + nie));
}

#endif
