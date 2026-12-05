/********************************************************************************/
/*  Native VTU output without the VTK library (Open_TCAD, 2026).                 */
/*                                                                              */
/*  Genius builds its .vtu output with a small part of the VTK 5 object API:     */
/*  vtkUnstructuredGrid, vtkPoints, vtkFloatArray / vtkIntArray / vtkDoubleArray, */
/*  vtkIdList, vtkPointData / vtkCellData and vtkXMLUnstructuredGridWriter.      */
/*  When Genius is configured without VTK (HAVE_VTK undefined), this header      */
/*  supplies those classes with the same calls, so vtk_io.cc and vtk2_io.cc      */
/*  write the same XML UnstructuredGrid files: the Genius region / boundary      */
/*  header, point and cell data, points and cells, as appended, base64-encoded,  */
/*  uncompressed data (VTK's "appended" format; ParaView and VTK read it).       */
/*  Reading .vtu files (IMPORT VTKFile) still needs a VTK build.                 */
/********************************************************************************/

#ifndef __vtk_native_h__
#define __vtk_native_h__

#ifndef HAVE_VTK

#include <cstdint>
#include <cstring>
#include <fstream>
#include <ostream>
#include <sstream>
#include <string>
#include <vector>

#define GENIUS_NATIVE_VTU 1
#define VTK_MAJOR_VERSION 5
#define VTK_MINOR_VERSION 8

typedef long long vtkIdType;

// VTK cell type numbers (vtkCellType.h)
enum
{
  VTK_EMPTY_CELL = 0, VTK_VERTEX = 1, VTK_LINE = 3, VTK_TRIANGLE = 5, VTK_QUAD = 9, VTK_TETRA = 10,
  VTK_HEXAHEDRON = 12, VTK_WEDGE = 13, VTK_PYRAMID = 14, VTK_QUADRATIC_EDGE = 21,
  VTK_QUADRATIC_TRIANGLE = 22, VTK_QUADRATIC_QUAD = 23, VTK_QUADRATIC_TETRA = 24,
  VTK_QUADRATIC_HEXAHEDRON = 25, VTK_BIQUADRATIC_QUAD = 28, VTK_HIGHER_ORDER_WEDGE = 65
};

class vtkNativeObject
{
public:
  vtkNativeObject() : _refs(1) {}
  virtual ~vtkNativeObject() {}
  void Delete() { if (--_refs == 0) delete this; }
  void Register() { ++_refs; }
private:
  int _refs;
};

/** a named data array; values are kept as double and written in the array's own type */
class vtkNativeDataArray : public vtkNativeObject
{
public:
  vtkNativeDataArray(const char *type) : _type(type), _components(1) {}
  void SetName(const char *name) { _name = name ? name : ""; }
  const std::string & name() const { return _name; }
  void SetNumberOfComponents(int n) { _components = n > 0 ? n : 1; }
  int components() const { return _components; }
  void SetNumberOfTuples(vtkIdType n) { _values.resize(static_cast<size_t>(n) * _components); }
  void SetNumberOfValues(vtkIdType n) { _values.resize(static_cast<size_t>(n)); }
  void SetValue(vtkIdType i, double v) { _values.at(static_cast<size_t>(i)) = v; }
  void InsertValue(vtkIdType i, double v)
  {
    if (static_cast<size_t>(i) >= _values.size()) _values.resize(static_cast<size_t>(i) + 1);
    _values[static_cast<size_t>(i)] = v;
  }
  template <typename T> void InsertTuple(vtkIdType i, const T *tuple)
  {
    for (int c = 0; c < _components; ++c) InsertValue(i * _components + c, static_cast<double>(tuple[c]));
  }
  const std::vector<double> & values() const { return _values; }
  const char * type() const { return _type; }
private:
  const char *_type;
  std::string _name;
  int _components;
  std::vector<double> _values;
};

class vtkFloatArray : public vtkNativeDataArray
{
public:
  static vtkFloatArray * New() { return new vtkFloatArray; }
protected:
  vtkFloatArray() : vtkNativeDataArray("Float32") {}
};

class vtkDoubleArray : public vtkNativeDataArray
{
public:
  static vtkDoubleArray * New() { return new vtkDoubleArray; }
protected:
  vtkDoubleArray() : vtkNativeDataArray("Float64") {}
};

class vtkIntArray : public vtkNativeDataArray
{
public:
  static vtkIntArray * New() { return new vtkIntArray; }
protected:
  vtkIntArray() : vtkNativeDataArray("Int32") {}
};

class vtkPoints : public vtkNativeObject
{
public:
  static vtkPoints * New() { return new vtkPoints; }
  template <typename T> void InsertPoint(vtkIdType i, const T *p)
  {
    if (static_cast<size_t>(3 * i + 3) > _xyz.size()) _xyz.resize(static_cast<size_t>(3 * i + 3), 0.0);
    for (int c = 0; c < 3; ++c) _xyz[static_cast<size_t>(3 * i + c)] = static_cast<double>(p[c]);
  }
  const std::vector<double> & xyz() const { return _xyz; }
private:
  std::vector<double> _xyz;
};

class vtkIdList : public vtkNativeObject
{
public:
  static vtkIdList * New() { return new vtkIdList; }
  void SetNumberOfIds(vtkIdType n) { _ids.resize(static_cast<size_t>(n)); }
  void SetId(vtkIdType i, vtkIdType id) { _ids.at(static_cast<size_t>(i)) = id; }
  const std::vector<vtkIdType> & ids() const { return _ids; }
private:
  std::vector<vtkIdType> _ids;
};

/** point or cell data: the arrays in the order they were added (the grid owns them) */
class vtkNativeFieldData
{
public:
  ~vtkNativeFieldData() { for (size_t i = 0; i < _arrays.size(); ++i) _arrays[i]->Delete(); }
  void AddArray(vtkNativeDataArray *array) { array->Register(); _arrays.push_back(array); }
  const std::vector<vtkNativeDataArray *> & arrays() const { return _arrays; }
private:
  std::vector<vtkNativeDataArray *> _arrays;
};
typedef vtkNativeFieldData vtkPointData;
typedef vtkNativeFieldData vtkCellData;

class vtkUnstructuredGrid : public vtkNativeObject
{
public:
  static vtkUnstructuredGrid * New() { return new vtkUnstructuredGrid; }
  ~vtkUnstructuredGrid() { if (_points) _points->Delete(); }
  void SetPoints(vtkPoints *points)
  {
    if (points) points->Register();
    if (_points) _points->Delete();
    _points = points;
  }
  void Allocate(vtkIdType n) { _types.reserve(static_cast<size_t>(n)); _offsets.reserve(static_cast<size_t>(n)); }
  vtkIdType InsertNextCell(int type, vtkIdList *pts)
  {
    const std::vector<vtkIdType> &ids = pts->ids();
    _connectivity.insert(_connectivity.end(), ids.begin(), ids.end());
    _offsets.push_back(static_cast<vtkIdType>(_connectivity.size()));
    _types.push_back(static_cast<unsigned char>(type));
    return static_cast<vtkIdType>(_types.size()) - 1;
  }
  vtkPointData * GetPointData() { return &_point_data; }
  vtkCellData * GetCellData() { return &_cell_data; }
  vtkPoints * points() const { return _points; }
  const std::vector<vtkIdType> & connectivity() const { return _connectivity; }
  const std::vector<vtkIdType> & offsets() const { return _offsets; }
  const std::vector<unsigned char> & types() const { return _types; }
protected:
  vtkUnstructuredGrid() : _points(0) {}
private:
  vtkPoints *_points;
  std::vector<vtkIdType> _connectivity, _offsets;
  std::vector<unsigned char> _types;
  vtkNativeFieldData _point_data, _cell_data;
};

/** XML UnstructuredGrid writer. WriteHeader() is called after the VTKFile start tag, so a subclass can
    insert its own XML there (Genius writes its region / boundary table); Stream is the output. */
class vtkXMLUnstructuredGridWriter : public vtkNativeObject
{
public:
  static vtkXMLUnstructuredGridWriter * New() { return new vtkXMLUnstructuredGridWriter; }
  void SetInput(vtkUnstructuredGrid *grid) { _grid = grid; }
  void SetFileName(const char *name) { _file = name ? name : ""; }
  int Write();
protected:
  vtkXMLUnstructuredGridWriter() : Stream(0), _grid(0) {}
  virtual int WriteHeader() { return 1; }
  std::ostream *Stream;
private:
  vtkUnstructuredGrid *_grid;
  std::string _file;
};

namespace vtk_native
{
  inline std::string base64(const std::string &bytes)
  {
    static const char table[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve((bytes.size() + 2) / 3 * 4);
    size_t i = 0;
    for (; i + 2 < bytes.size(); i += 3)
    {
      const unsigned v = (static_cast<unsigned char>(bytes[i]) << 16) |
                         (static_cast<unsigned char>(bytes[i + 1]) << 8) | static_cast<unsigned char>(bytes[i + 2]);
      out += table[(v >> 18) & 63]; out += table[(v >> 12) & 63]; out += table[(v >> 6) & 63]; out += table[v & 63];
    }
    if (i < bytes.size())
    {
      unsigned v = static_cast<unsigned char>(bytes[i]) << 16;
      if (i + 1 < bytes.size()) v |= static_cast<unsigned char>(bytes[i + 1]) << 8;
      out += table[(v >> 18) & 63]; out += table[(v >> 12) & 63];
      out += (i + 1 < bytes.size()) ? table[(v >> 6) & 63] : '=';
      out += '=';
    }
    return out;
  }

  template <typename T> std::string raw(const std::vector<double> &values)
  {
    std::string bytes(values.size() * sizeof(T), '\0');
    for (size_t i = 0; i < values.size(); ++i)
    {
      const T v = static_cast<T>(values[i]);
      std::memcpy(&bytes[i * sizeof(T)], &v, sizeof(T));
    }
    return bytes;
  }

  /** one appended block: the UInt32 byte count and the data, base64-encoded together */
  inline std::string block(const std::string &data)
  {
    const uint32_t n = static_cast<uint32_t>(data.size());
    std::string bytes(reinterpret_cast<const char *>(&n), sizeof(n));
    return base64(bytes + data);
  }

  inline std::string encode(const char *type, const std::vector<double> &values)
  {
    if (!std::strcmp(type, "Float32")) return block(raw<float>(values));
    if (!std::strcmp(type, "Float64")) return block(raw<double>(values));
    if (!std::strcmp(type, "Int32")) return block(raw<int32_t>(values));
    if (!std::strcmp(type, "Int64")) return block(raw<int64_t>(values));
    return block(raw<uint8_t>(values));
  }

  inline void range(const std::vector<double> &v, double &lo, double &hi)
  {
    lo = hi = 0.0;
    for (size_t i = 0; i < v.size(); ++i)
    {
      if (i == 0 || v[i] < lo) lo = v[i];
      if (i == 0 || v[i] > hi) hi = v[i];
    }
  }
}

inline int vtkXMLUnstructuredGridWriter::Write()
{
  if (!_grid || _file.empty()) return 0;
  std::ofstream file(_file.c_str(), std::ios::out | std::ios::binary);
  if (!file) return 0;

  std::string appended;
  std::ostringstream body;
  body.precision(10);
  auto data_array = [&](const char *type, const std::string &name, int components, const std::vector<double> &values)
  {
    double lo, hi;
    vtk_native::range(values, lo, hi);
    body << "        <DataArray type=\"" << type << "\"";
    if (!name.empty()) body << " Name=\"" << name << "\"";
    if (components > 1) body << " NumberOfComponents=\"" << components << "\"";
    body << " format=\"appended\" RangeMin=\"" << lo << "\" RangeMax=\"" << hi << "\" offset=\""
         << appended.size() << "\" />\n";
    appended += vtk_native::encode(type, values);
  };

  const vtkPoints *points = _grid->points();
  const std::vector<double> no_points;
  const std::vector<double> &xyz = points ? points->xyz() : no_points;
  const size_t n_points = xyz.size() / 3, n_cells = _grid->types().size();

  body << "  <UnstructuredGrid>\n";
  body << "    <Piece NumberOfPoints=\"" << n_points << "\" NumberOfCells=\"" << n_cells << "\">\n";
  body << "      <PointData>\n";
  for (size_t a = 0; a < _grid->GetPointData()->arrays().size(); ++a)
  {
    const vtkNativeDataArray *array = _grid->GetPointData()->arrays()[a];
    data_array(array->type(), array->name(), array->components(), array->values());
  }
  body << "      </PointData>\n      <CellData>\n";
  for (size_t a = 0; a < _grid->GetCellData()->arrays().size(); ++a)
  {
    const vtkNativeDataArray *array = _grid->GetCellData()->arrays()[a];
    data_array(array->type(), array->name(), array->components(), array->values());
  }
  body << "      </CellData>\n      <Points>\n";
  data_array("Float32", "Points", 3, xyz);
  body << "      </Points>\n      <Cells>\n";
  std::vector<double> connectivity(_grid->connectivity().begin(), _grid->connectivity().end());
  std::vector<double> offsets(_grid->offsets().begin(), _grid->offsets().end());
  std::vector<double> types(_grid->types().begin(), _grid->types().end());
  data_array("Int64", "connectivity", 1, connectivity);
  data_array("Int64", "offsets", 1, offsets);
  data_array("UInt8", "types", 1, types);
  body << "      </Cells>\n    </Piece>\n  </UnstructuredGrid>\n";

  file << "<?xml version=\"1.0\"?>\n"
       << "<VTKFile type=\"UnstructuredGrid\" version=\"0.1\" byte_order=\"LittleEndian\" header_type=\"UInt32\">\n";
  Stream = &file;
  WriteHeader();
  Stream = 0;
  file << body.str();
  file << "  <AppendedData encoding=\"base64\">\n   _" << appended << "\n  </AppendedData>\n</VTKFile>\n";
  return file.good() ? 1 : 0;
}

#endif // !HAVE_VTK
#endif // __vtk_native_h__
