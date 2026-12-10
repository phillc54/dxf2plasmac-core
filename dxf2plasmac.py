import math
import pickle
from datetime import datetime
from itertools import chain as ichain
from pathlib import Path
from typing import cast

from ezdxf import bbox, edgeminer, edgesmith, transform
from ezdxf.addons import text2path
from ezdxf.addons.mtxpl import MTextExplode
from ezdxf.entities.attrib import Attrib
from ezdxf.entities.lwpolyline import LWPolyline
from ezdxf.entities.polyline import Polyline
from ezdxf.entities.text import Text
from ezdxf.filemanagement import readfile
from ezdxf.groupby import groupby
from ezdxf.lldxf.const import DXFError, DXFStructureError
from ezdxf.math import Matrix44, Vec2, is_point_in_polygon_2d
from ezdxf.path import Path as ezPath
from ezdxf.path import make_path
from shapely import BufferJoinStyle
from shapely.geometry import MultiPolygon, Polygon

VERSION = '0.1.0'
epsilon = 1e-6
join_style = BufferJoinStyle.round # round, mitre, or bevel

class DXF2Plasmac:
    def __init__(self, units='metric'):
        self.units = units
        self.paths = {}
        self.shape_points = {}
        self.spot_points = {}
        self.cut_points = {}
        self.sequences = {}
        self.layers = []
        self.ignored = []
        self.dxf_file = ''
        self.loaded_file = ''
        self.lead_type = 'arc'
        self.lead_length = 3.0
        self.last_cut = (0.0, 0.0)
        self.flattening_distance = 0.01
        self.gap_tolerance = 0.01
        self.lead_angle = 45
        self.precision = 2
        self.small_hole_dia = 32.0
        self.small_hole_speed = 60
        self.small_hole_type = 0
        self.spot_diameter = 0
        unit = 'G20 ; units in inches' if self.units == 'imperial' else 'G21 ; units in millimeters'
        blend = 0.004 if self.units == 'imperial' else 0.1
        self.pre_amble = (
            f'{unit}\n'
            'G40 ; cancel cutter compensation\n'
            'G49 ; cancel tool compensation\n'
            f'G64 P{blend} ; path blending tolerance\n'
            'G80 ; cancel canned cycle\n'
            'G90 ; absolute positioning\n'
            'G92.1 ; cancel G92 offsets\n'
            'G94 ; feed rate = units per minute\n'
            'G97 ; spindle mode = rpm')
        self.post_amble = self.pre_amble
        self.doc = ''
        self.error = ''
        self.warning = []
        self.size = (0.0, 0.0)
        self.kerf = 1.0
        self.material = {}
        self.material_names = []
        self.material_dict = {}

    def _reset(self):
        ''' clear previous file state before loading a new dxf '''
        self.doc = ''
        self.layers = []
        self.paths = {}
        self.sequences = {}
        self.size = (0.0, 0.0)
        self.dxf_file = ''
        self.loaded_file = ''
        self.error = ''
        self.warning = []

    def _open_doc(self, dxf_file):
        ''' open a dxf file '''
        try:
            self.doc = readfile(dxf_file)
        except OSError:
            self.error = 'Not a DXF file or a generic I/O error.'
        except DXFStructureError:
            self.error = 'Invalid or corrupted DXF file.'
        except DXFError as e:
            self.error = f'\n{e}\nWhile attempting to open dxf_file\n'
        except Exception as e:
            self.error = f'{type(e).__name__} opening {dxf_file}\n{e}'

    def reload_file(self):
        ''' reload the current file or project '''
        if self.loaded_file and self.dxf_file:
            self.open_dxf(self.dxf_file)
        elif self.loaded_file and not self.dxf_file:
            self.open_project(self.loaded_file)

    def open_dxf(self, file):
        self._reset()
        self.dxf_file = file
        self.loaded_file = file
        self._open_doc(file)
        if not self.error:
            self._get_paths()
            self._set_external_paths()
            if self.spot_diameter:
                self._set_spotting_paths()
            self.get_points('shape')
            self.get_points('spot')
            self.get_points('cut')

    def open_project(self, file):
        self._reset()
        self.loaded_file = file
        try:
            with open(file, 'rb') as f:
                data = pickle.load(f)
            self.doc = data['doc']
            self.paths = data['paths']
            self.shape_points = data['shape_points']
            self.cut_points = data['cut_points']
            self.spot_points = data['spot_points']
            self.sequences = data['sequences']
            self.ignored = data['ignored']
            self.layers = data['layers']
            self.size = data['size']
            self.spot_diameter = data['spot_diameter']
            self.small_hole_type = data['small_hole_type']
            # NOTE: if we add to this in future then we need to work it so that it is backwards compatible
        except Exception as e:
            self.error = f'{type(e).__name__} opening project {Path(file).name}\n{e}'
            return
        self.dxf_file = ''
        self.loaded_file = file
        self.last_cut = (0.0, 0.0)

    def save_project(self, file):
        self.error = ''
        self.warning = []
        data = {
            'doc': self.doc,
            'paths': self.paths,
            'shape_points': self.shape_points,
            'cut_points': self.cut_points,
            'spot_points': self.spot_points,
            'sequences': self.sequences,
            'ignored': self.ignored,
            'layers': self.layers,
            'size': self.size,
            'spot_diameter': self.spot_diameter,
            'small_hole_type': self.small_hole_type
            # NOTE: if we add to this in future then we need to work it so that it is backwards compatible
        }
        try:
            with open(file, 'wb') as f:
                pickle.dump(data, f)
        except Exception as e:
            self.error = f'{type(e).__name__} saving project {Path().name}\n{e}'

# path gathering ##############################################################
    def _get_paths(self, ):
        ''' load a dxf file, convert entities to paths, and build cut sequences '''
        self._dxf_to_paths()
        for layer in self.layers:
            self.sequences[layer] = {'cut': [], 'spot': [], 'start': {}, 'external': {}, 'lead-in': {},}
            for n in self.paths[layer]:
                self.sequences[layer]['cut'].append(n)
                # circles start at 0 degrees; lines start at segment 0
                self.sequences[layer]['start'][n] = 0
                self.sequences[layer]['external'][n] = False
                self.sequences[layer]['lead-in'][n] = {
                    'type': self.lead_type,
                    'length': self.lead_length,
                    'angle': self.lead_angle,
                    'valid': True,
                }

    def _dxf_to_paths(self):
        ''' scale geometry, centre at origin, and chain entities into paths '''
        # attempt scaling the dxf file
        # check for inches, feet, millimeters, centimeters, and meters
        # surely no other units for a plasma cut drawing 🤷‍♂️
        scales_m = {4: 1, 5: 10, 6: 1000}
        scales_i = {1: 1, 2: 12}
        u = self.doc.units
        # probably a metric dxf
        if u in [4, 5, 6]:
            scale = scales_m[u] / 25.4 if self.units == 'imperial' else scales_m[u]
        # probably a imperial DXF
        elif u in [1, 2]:
            scale = scales_i[u] if self.units == 'imperial' else 25.4 * scales_i[u]
        # unknown so scale is 1
        else:
           scale = 1
        # rescale if required
        if scale != 1:
            matrix = Matrix44.scale(scale)
            transform.inplace(self.doc.modelspace(), matrix)
        # get extents
        msp = self.doc.modelspace()
        bb = bbox.extents(msp)
        if bb.has_data:
            self.size = (round(bb.size.x, 2), round(bb.size.y, 2))
        # move bounding box to origin
        matrix = Matrix44.translate(bb.extmin[0] / -2, bb.extmin[1] / -2, 0)
        transform.inplace(self.doc.modelspace(), matrix)
        for block in self.doc.blocks:
            if not block.is_any_paperspace:
                transform.inplace(block, matrix)
        # reload modelspace after scaling
        msp = self.doc.modelspace()
        # explode MTEXT into TEXT
        with MTextExplode(msp) as xpl:
            for mtext in list(msp.query("MTEXT")):
                xpl.explode(mtext)
        # convert TEXT into virtual LWPOLYLINES
        virtual_polylines = []
        for text in msp.query("TEXT"):
            if isinstance(text, (Text, Attrib)):
                virtual_polylines.extend(text2path.virtual_entities(text, kind=text2path.Kind.LWPOLYLINES))
        # explode closed virtual LWPOLYLINES into virtual LINE and ARC
        primitives = ichain.from_iterable(
            lwpoly.virtual_entities() for lwpoly in virtual_polylines
        )
        text_edges = list(edgesmith.edges_from_entities_2d(primitives))
        # build a list of layers containing valid entities
        entities_by_layer = groupby(
            entities=msp.query('LINE SPLINE LWPOLYLINE POLYLINE ARC CIRCLE TEXT'),
            dxfattrib='layer',
        )
        for layer in self.doc.layers:
            layer_name = layer.dxf.name
            layer_entities = entities_by_layer.get(layer_name, [])
            if layer_entities:
                self.layers.append(layer_name)
        # store entities by layer
        for layer in self.layers:
            self.paths[layer] = {}
            layer_entities = entities_by_layer.get(layer, [])
            lines = [e for e in layer_entities if e.dxftype() == 'LINE']
            splines = [e for e in layer_entities if e.dxftype() == 'SPLINE']
            polylines = [e for e in layer_entities if e.dxftype() in ('LWPOLYLINE', 'POLYLINE')]
            arcs = [e for e in layer_entities if e.dxftype() == 'ARC']
            circles = [e for e in layer_entities if e.dxftype() == 'CIRCLE']
            # get edges
            edges = []
            edges.extend(
                edgesmith.edges_from_entities_2d(lines, gap_tol=self.gap_tolerance)
            )
            edges.extend(
                edgesmith.edges_from_entities_2d(splines, gap_tol=self.gap_tolerance)
            )
            for polyline in polylines:
                if isinstance(polyline, (LWPolyline, Polyline)):
                    edges.extend(
                        edgesmith.edges_from_entities_2d(
                            polyline.explode(), gap_tol=self.gap_tolerance
                        )
                    )
            for entity in arcs:
                edge = edgesmith.make_edge_2d(entity)
                if edge is not None:
                    edges.append(edge)
            edges.extend(text_edges)
            # get all edge chains
            if edges:
                deposit = edgeminer.Deposit(edges, gap_tol=self.gap_tolerance)
                chains = edgeminer.find_all_simple_chains(deposit)
                # make a path from each chain
                for n, chain in enumerate(chains):
                    path = ezPath()
                    for edge in chain:
                        entity = edge.payload
                        if entity:
                            entity_path = make_path(entity)
                            if edge.is_reverse:
                                entity_path = entity_path.reversed()
                            if len(path) == 0:
                                path = entity_path
                            else:
                                path.append_path(entity_path)
                    # close the path if it is closer than gap_tolerance and not closed
                    if path.start.isclose(path.end, abs_tol=self.gap_tolerance) and not path.is_closed:
                        path.close()
                    self.paths[layer][n] = path
            # process circles
            start = len(self.paths[layer]) - 1
            for n, circle in enumerate(circles):
                self.paths[layer][start + n + 1] = {'cp': circle.dxf.center, 'r': circle.dxf.radius}

    def _set_external_paths(self):
        ''' identify outer contours vs nested internal cutouts '''
        for layer in self.layers:
            polygons = {}
            for key, path in self.paths[layer].items():
                if isinstance(path, dict): # rough diamond to imitate circles
                    vertices = [Vec2(path['cp'][0]-path['r'], path['cp'][1])]
                    vertices.append(Vec2(path['cp'][0], path['cp'][1]+path['r']))
                    vertices.append(Vec2(path['cp'][0]+path['r'], path['cp'][1]))
                    vertices.append(Vec2(path['cp'][0], path['cp'][1]-path['r']))
                else:
                    vertices = list(path.flattening(distance=self.flattening_distance))
                polygons[key] = [Vec2(v) for v in vertices]
            external_cuts = []
            # check each path to see if it is nested inside any other path
            for key, poly in polygons.items():
                # if a path has no vertices
                if not poly:
                    continue
                # get the first vertex to test for containment
                test_point = poly[0]
                is_nested = False
                for other_key, other_poly in polygons.items():
                    if key == other_key:
                        continue
                    # test if nested
                    if is_point_in_polygon_2d(test_point, other_poly) == 1:
                        is_nested = True
                        break  # it is a inner path, skip to the next one
                # if not nested then it is an outer shape
                if not is_nested:
                    external_cuts.append(key)
            # set external cuts and do them last
            for cut in external_cuts:
                self.sequences[layer]['cut'].remove(cut)
                self.sequences[layer]['cut'].append(cut)
                self.sequences[layer]['external'][cut] = True

    def _set_spotting_paths(self):
        for layer in self.layers:
            first_cut = 0
            for key, path in self.paths[layer].items():
                # only process circles
                if isinstance(path, dict) and path['r'] < self.spot_diameter / 2:
                    self.sequences[layer]['cut'].remove(key)
                    self.sequences[layer]['spot'].append(key)
                    first_cut += 1

# changes #####################################################################
    def toggle_side(self, layer, cut):
        self.sequences[layer]['external'][cut] = not self.sequences[layer]['external'][cut]
        self.sequences[layer]['start'][cut] = 0
        self.sequences[layer]['lead-in'][cut]['type'] = self.lead_type
        self.get_points('cut')

    def toggle_lead(self, layer, cut):
        self.sequences[layer]['start'][cut] = 0
        if self.sequences[layer]['lead-in'][cut]['type'] == 'line':
            self.sequences[layer]['lead-in'][cut]['type'] = 'arc'
        else:
            self.sequences[layer]['lead-in'][cut]['type'] = 'line'
        self.get_points('cut')

    def change_lead_in_angle(self, layer, cut, angle):
        self.sequences[layer]['lead-in'][cut]['angle'] = angle
        self.get_points('cut')

    def change_lead_in_length(self, layer, cut, length):
        self.sequences[layer]['lead-in'][cut]['length'] = length
        self.get_points('cut')

    def change_start_angle(self, layer, cut, angle):
        self.sequences[layer]['start'][cut] = angle
        self.get_points('cut')

    def change_cut_sequence(self, mode, layer, cut, sequence):
        self.sequences[layer][mode].remove(cut)
        self.sequences[layer][mode].insert(sequence - 1, cut)
        self.get_points(mode)
        # needed because last spot point may change
        if mode == 'spot':
            self.get_points('cut')

    def change_start_segment(self, layer, cut, segment):
        self.sequences[layer]['start'][cut] = segment
        self.get_points('cut')

    def change_spot_size(self, spot):
        self.spot_diameter = spot
        if self.loaded_file:
            for layer in self.layers:
                # clear existing spotting list
                for cut in self.sequences[layer]['spot']:
                    self.sequences[layer]['cut'].insert(cut, cut)
                self.sequences[layer]['spot'] = []
            # get new spotting list
            self._set_spotting_paths()
            self.get_points('spot')
            self.get_points('cut')

    def change_kerf_width(self, kerf):
        try:
            self.kerf = float(kerf)
            if self.loaded_file:
                self.get_points('cut', True)
        except ValueError:
            pass


# point gathering #############################################################
    def get_points(self, mode: str, reset=False):
        self.error = ''
        self.warning = []
        points = {}
        last_cut = (0.0, 0.0)
        if mode == 'cut' and self.spot_points:
            ll = next(reversed(self.spot_points)) # last layer
            lc = next(reversed(self.spot_points[ll])) # last cut
            ls = 2 # last segment
            last_cut = self.spot_points[ll][lc][ls]['cp']
        for layer in self.layers:
            if layer in self.ignored:
                continue
            if mode == 'spot':
                paths = self.sequences[layer]['spot']
                if not paths: continue
            elif mode == 'cut':
                paths = self.sequences[layer]['cut']
                if not paths: continue
            else:
                paths = self.sequences[layer]['spot'] + self.sequences[layer]['cut']
                if not paths: continue
            points[layer] = {}
            for n in paths:
                points[layer][n], last_cut, warning, error = self._path_to_points(mode, self.paths[layer][n], layer, n, last_cut, reset)
                self.warning.extend(warning)
                self.error = error
        if mode == 'spot':
            self.spot_points = points
        elif mode == 'cut':
            self.cut_points = points
        else:
            self.shape_points = points

    def _path_to_points(self, mode, path, layer, path_num, last_cut, reset=False):
        external_cut = self.sequences[layer]['external'][path_num]
        offset = float(self.kerf) / 2 if external_cut else float(self.kerf) / -2
        l_length = self.sequences[layer]['lead-in'][path_num]['length']
        l_angle = self.sequences[layer]['lead-in'][path_num]['angle']
        arc_lead = self.sequences[layer]['lead-in'][path_num]['type'] == 'arc'
        points_dict = {}
        error = ''
        warning = []
        # circles
        if isinstance(path, dict):
            # circle center point
            xc = path['cp'][0]
            yc = path['cp'][1]
            # spot this hole
            if mode == 'spot':
                r = 0.002 if self.units == 'imperial' else 0.5
                points_dict[0] = {'seg': 0, 'start': last_cut, 'end': (xc, yc)}
                points_dict[1] = {'seg': 1, 'start': (xc, yc), 'end': (xc, yc)}
                points_dict[2] = {'seg': 2, 'start': (xc, yc), 'end': (xc, yc), 'cp': (xc, yc), 'r': r, 'g': 0}
                self.sequences[layer]['lead-in'][path_num]['type'] = 'line'
            # cut path
            elif mode == 'cut':
                # base angle for lead-ins
                ang = self.sequences[layer]['start'][path_num]
                # set radius to cut path rather than shape
                r = path['r'] + offset
                # lead-in cannot be greater than radius
                ll = min(l_length, r)
                # external is clockwise
                g = 2 if external_cut else 3
                lg = 3
                # circle start point
                xs = xc + r * math.cos(math.radians(ang))
                ys = yc + r * math.sin(math.radians(ang))
                # small internal hole
                if r < self.small_hole_dia / 2 and not external_cut:
                    # leadin start
                    xl = xs - ll * math.cos(math.radians(ang))
                    yl = ys - ll * math.sin(math.radians(ang))
                    # write points
                    points_dict[0] = {'seg': 0, 'start': last_cut, 'end': (xl, yl)}
                    points_dict[1] = {'seg': 1, 'start': (xl, yl), 'end': (xs, ys)}
                    points_dict[2] = {'seg': 2, 'start': (xs, ys), 'end': (xs, ys), 'cp': (xc, yc), 'r': r, 'g': g}
                    self.sequences[layer]['lead-in'][path_num]['type'] = 'line'
                # standard hole
                else:
                    # get radius for correct lead-in length
                    lr = 2 * ll / math.pi
                    # angle from circle center to arc lead-in center
                    lead_center_angle = ang if external_cut else 180 + ang
                    # angle from arc lead-in center to arc lead-in start
                    lead_start_angle = 90 + ang if external_cut else 270 + ang
                    # lead-in center point
                    lead_cp_x = xs + lr * math.cos(math.radians(lead_center_angle))
                    lead_cp_y = ys + lr  * math.sin(math.radians(lead_center_angle))
                    if arc_lead:
                        # leadin start point
                        lead_start_x = lead_cp_x + lr * math.cos(math.radians(lead_start_angle))
                        lead_start_y = lead_cp_y + lr  * math.sin(math.radians(lead_start_angle))
                    else:
                        # angle from circle start to line lead-in start
                        a = 90 + ang - l_angle if external_cut else 270 + ang - l_angle
                        # lead-in start point
                        lead_start_x = xs + l_length * math.cos(math.radians(a))
                        lead_start_y = ys + l_length * math.sin(math.radians(a))
                    # write points
                    points_dict[0] = {'seg': 0, 'start': last_cut, 'end': (lead_start_x, lead_start_y)}
                    points_dict[1] = {'seg': 1, 'start': (lead_start_x, lead_start_y), 'end': (xs, ys)}
                    if arc_lead:
                        arc_data = {'cp': (lead_cp_x, lead_cp_y), 'r': lr, 'sa': lead_start_angle, 'e': 90, 'g': lg}
                        points_dict[1].update(arc_data)
                    points_dict[2] = {'seg': 2, 'start': (xs, ys), 'end': (xs, ys), 'cp': (xc, yc), 'r': r, 'g': g}
            # shape path
            else:
                r = path['r']
                # write points
                points_dict[0] = {'seg': 0}
                points_dict[1] = {'seg': 1}
                points_dict[2] = {'seg': 2, 'start': (xc + r, yc), 'end': (xc + r, yc), 'cp': (xc, yc), 'r': r}
        # lines
        else:
            # these are to keep pyright quiet
            lxc, lyc, lsa, lr = 0.0, 0.0, 0.0, 0.0
            # create list of vertexes
            vertices = list(path.flattening(distance=self.flattening_distance))
            # offset every vertex and set cut direction if this is a closed cut
            if mode == 'cut' and path.is_closed:
                poly = Polygon(vertices).buffer(0)
                offset_poly = cast(Polygon | MultiPolygon, poly.buffer(offset, join_style=join_style))
                if offset_poly.is_empty:
                    warning.append(f'Shape {path_num} is too constricted to offset')
                    return None
                # cater for Polygon or MultPolygon if shape squeezed enough to break into parts
                polys = [offset_poly] if isinstance(offset_poly, Polygon) else list(offset_poly.geoms)# type: ignore
                # check if kerf width too large
                if len(polys) > 1:
                    error = 'Shape has been cropped,\n\nTry a smaller kerf width'
                # use only the largest result
                largest = max(polys, key=lambda p: p.area)
                vertices = list(largest.exterior.coords)
            # set counter clockwise and internal as the default
            if not external_cut:
                vertices.reverse()
            # create list of segments, empty points at 0 and 1 to account for rapid and lead-in
            segments = [[], []]
            for n, v in enumerate(vertices):
                if n < len(vertices) - 1:
                    segments.append([v, vertices[n + 1]])
            seg_list = list(range(len(segments)))
            s_list = []
            if mode == 'cut':
                idx = self.sequences[layer]['start'][path_num] if not reset else 0
                self.sequences[layer]['lead-in'][path_num]['valid'] = True
                if idx==0:
                    default = True # use default start segment
                    idx=2
                else:
                    default = False # use custom start segment
                s1 = seg_list[:2] # first two are rapid and lead-in
                s2 = seg_list[idx:] # from index to end
                s3 = seg_list[2:idx] # from beginning to index
                s_list = s1 + s2 + s3
                if path.is_closed:
                    # these are to keep pyright quiet
                    xs, ys, xm, ym, lxs, lys = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
                    # radius for arc leadin
                    lr = 2 * l_length / math.pi
                    # offset for line leadin
                    ll = l_length * math.sin(math.radians(self.lead_angle))
                    # base offset distance
                    offset = lr if arc_lead else ll
                    # loop until leadin fits
                    while 1:
                        # segment start point
                        xs = segments[idx][0][0]
                        ys = segments[idx][0][1]
                        # segment end point
                        xe = segments[idx][1][0]
                        ye = segments[idx][1][1]
                        # segment mid point
                        xm = (xs + xe) / 2
                        ym = (ys + ye) / 2
                        # segment angle
                        ang = math.atan2(ye - ys, xe - xs)
                        # get lead-in points
                        if arc_lead:
                            # lead-in center
                            lxc = xm + lr * math.cos(ang+math.radians(90))
                            lyc = ym + lr * math.sin(ang+math.radians(90))
                            # lead-in start
                            lxs = lxc - lr * math.cos(ang)
                            lys = lyc - lr * math.sin(ang)
                            # lead-in start angle
                            lsa = math.degrees(math.atan2(lys-lyc, lxs-lxc))
                        else:
                            # lead-in start
                            lxs = xm + l_length * math.cos(ang+math.radians(180 - l_angle))
                            lys = ym + l_length * math.sin(ang+math.radians(180 - l_angle))
                        # attempt to ensure the lead-in start is:
                        #   inside the cut for an internal cut
                        #   outside the cut for an external cut
                        if default:
                            poly = Polygon(vertices)
                            o = offset * 0.95 if external_cut else offset * -0.95
                            leadin_poly: Polygon | MultiPolygon = poly.buffer(o, join_style=join_style)
                            side = -1 if external_cut else 1
                            valid = False
                            # some small shapes may be split
                            # if leadin_poly.geom_type == 'MultiPolygon':
                            if isinstance(leadin_poly, MultiPolygon):
                                polys = [geom for geom in leadin_poly.geoms]
                            else:
                                polys = [leadin_poly]
                            for poly in polys:
                                # check leadin start distance from cut
                                leadins_poly = [Vec2(x, y) for x, y in poly.exterior.coords]
                                if is_point_in_polygon_2d(Vec2(lxs, lys), leadins_poly) == side:
                                    self.sequences[layer]['start'][path_num] = idx
                                    valid = True
                                    break
                            # valid lead-in so complete the cut
                            if valid:
                                break
                            idx += 1
                            # this run didn't work
                            if idx >= len(segments):
                                # less than kerf away so fail
                                if offset - float(self.kerf) < epsilon:
                                    warning.append(f'Could not find valid lead-in for cut {path_num}')
                                    self.sequences[layer]['lead-in'][path_num]['valid'] = False
                                    idx = 2
                                    self.sequences[layer]['start'][path_num] = idx
                                    break
                                # decrease the test distance and go again
                                else:
                                    offset -= float(self.kerf)
                                    offset = max(offset, float(self.kerf))
                                    idx = 2
                        else:
                            break
                    segments[0] = [last_cut, (lxs, lys)]
                    segments[1] = [(lxs, lys), (xm, ym)]
                    segments[idx][0] = (xm, ym)
                    segments.append([(xs, ys), (xm, ym)])
                    s_list.append(len(s_list))
                else:
                    segments[0] = [last_cut, (segments[2][0][0], segments[2][0][1])]
                    self.sequences[layer]['start'][path_num] = idx
            # add line points to the points dict
            lst = s_list if mode == 'cut' else seg_list
            for n, s in enumerate(lst):
                if segments[s]:
                    points_dict[n] = {
                        'seg': s,
                        'start': (segments[s][0][0], segments[s][0][1]),
                        'end': (segments[s][1][0], segments[s][1][1])
                    }
                    if mode == 'cut' and s == 1 and arc_lead:
                        points_dict[n]['cp'] = (lxc, lyc)
                        points_dict[n]['r'] = lr
                        points_dict[n]['sa'] = lsa
                        points_dict[n]['e'] = 90.0
                        points_dict[n]['g'] = 3
                else:
                    points_dict[n] = {'seg': s}
        last_cut = points_dict[len(points_dict)-1]['end']
        last_cut = (last_cut[0], last_cut[1])
        if error:
            warning = []
        return points_dict, last_cut, warning, error

# gcode stuff #################################################################
    def write_gcode(self, gcode_file: str):
        self.error = ''
        self.warning = []
        nu = self.material['nu']
        na = self.material['na']
        ph = self.material['ph']
        pd = self.material['pd']
        ch = self.material['ch']
        fr = self.material['fr']
        kw = self.material['kw']
        spot_code, cut_code = self._gcode_from_points()
        gcode = [f'; {Path(gcode_file).name} by dxf2plasmac']
        gcode.append(f'; {str(datetime.now()).rsplit(":", 1)[0]}\n')
        if '\\n' in self.pre_amble:
            code = self.pre_amble.split('\\n')
            gcode.extend(code)
        else:
            gcode.append(f'{self.pre_amble}')
        gcode.append('')
        if spot_code:
            gcode.append('F99999 ; fast motion for spotting\n')
            gcode.extend(spot_code)
        if cut_code:
            gcode.append('; configure a temporary material')
            gcode.append(f'(o=0, nu={nu}, na={na}, ph={ph}, pd={pd}, ch={ch}, fr={fr}, kw={kw})\n')
            if self.small_hole_type:
                gcode.append(f'#<h_velocity> = {self.small_hole_speed} ; small hole velocity = {self.small_hole_speed}%')
                gcode.append(f'#<h_diameter> = {self.small_hole_dia} ; small hole diameter')
                gcode.append(f'#<holes> = {self.small_hole_type} ; reduce velocity  for small holes\n')
            gcode.append('F#<_hal[plasmac.cut-feed-rate]> ; set feed rate\n')
            gcode.extend(cut_code)
        if '\\n' in self.post_amble:
            code = self.post_amble.split('\\n')
            gcode.extend(code)
        else:
            gcode.append(f'{self.post_amble}')
        gcode.append('')
        if self.small_hole_type:
            gcode.append('#<holes> = 0 ; disable hole sensing\n')
        gcode.append('M30')
        try:
            with open(gcode_file, 'w') as f:
                _ = f.write('\n'.join(gcode))
        except Exception as e:
            self.error = f'{type(e).__name__} writing gcode file {Path(gcode_file).name} \n{e}'

    def _gcode_from_points(self):
        spot_code = []
        cut_code = []
        for layer in self.layers:
            if layer not in self.ignored:
                for index, cut in enumerate(self.sequences[layer]['spot']):
                    points = self.spot_points[layer][cut]
                    spot_code.append(f'; layer:{layer}, spot:{index + 1}')
                    spot_code.append('G00' +
                        f' X{points[0]["end"][0]:.{self.precision}f}' +
                        f' Y{points[0]["end"][1]:.{self.precision}f}' +
                        ' ; rapid to start'
                    )
                    spot_code.append('M03 $2 S1 ; start spot')
                    spot_code.append(f'G01 X{points[0]["end"][0] + 0.000001} ; tiny move')
                    spot_code.append('M05 $2 ; stop spot\n')
                for index, cut in enumerate(self.sequences[layer]['cut']):
                    points = self.cut_points[layer][cut]
                    cut_code.append(f'; layer:{layer}, cut:{index + 1}')
                    raw = [p for p in points]
                    if len(raw) > 3:
                        s1 = raw[:2] # first two are rapid and lead-in
                        s2 = raw[self.sequences[layer]['start'][cut]:-1] # from cut start to second last point
                        s3 = raw[2:self.sequences[layer]['start'][cut]] # from beginning to cut start
                        s4 = [raw[-1]] # last point
                        segments = s1 + s2 + s3 + s4
                    else:
                        segments = raw
                    # iterate through the segments
                    for s in segments:
                        if 'start' not in points[s]:
                            continue
                        # circles
                        if 'cp' in points[s]:
                            i = points[s]['cp'][0] - points[s]['start'][0]
                            j = points[s]['cp'][1] - points[s]['start'][1]
                            cut_code.append(f'G0{points[s]["g"]}' +
                                f' X{points[s]["end"][0]:.{self.precision}f}' +
                                f' Y{points[s]["end"][1]:.{self.precision}f}' +
                                f' I{i:.{self.precision}f}' +
                                f' J{j:.{self.precision}f}'
                            )
                        # lines
                        else:
                            cmd = 'G00' if s == 0 else 'G01'
                            post = ' ; rapid to start' if s == 0 else ''
                            cut_code.append(f'{cmd}' +
                                f' X{points[s]["end"][0]:.{self.precision}f}' +
                                f' Y{points[s]["end"][1]:.{self.precision}f}' +
                                f'{post}'
                            )
                        if s == 0:
                            cut_code.append('M03 $0 S1 ; start torch')
                    cut_code.append('M05 $0 ; stop torch\n')
        return spot_code, cut_code

# material handling ###########################################################
    def load_materials(self, file):
        self.error = ''
        self.warning = []
        try:
            with open(file, 'r') as f:
                materials = f.readlines()
            temp = {}
            material = 0
            for line in materials:
                if line.startswith('[MATERIAL_NUMBER_'):
                    material = line.rsplit('_', 1)[1].strip().strip(']')
                    temp[material] = {'NUM': material}
                elif line.startswith('NAME'):
                    temp[material]['NAME'] = line.split('=')[1].strip()
                elif line.startswith('KERF_WIDTH'):
                    temp[material]['KERF_WIDTH'] = line.split('=')[1].strip()
                elif line.startswith('THC'):
                    temp[material]['THC'] = line.split('=')[1].strip()
                elif line.startswith('PIERCE_HEIGHT'):
                    temp[material]['PIERCE_HEIGHT'] = line.split('=')[1].strip()
                elif line.startswith('PIERCE_DELAY'):
                    temp[material]['PIERCE_DELAY'] = line.split('=')[1].strip()
                elif line.startswith('PUDDLE_JUMP_HEIGHT'):
                    temp[material]['PUDDLE_JUMP_HEIGHT'] = line.split('=')[1].strip()
                elif line.startswith('PUDDLE_JUMP_DELAY'):
                    temp[material]['PUDDLE_JUMP_DELAY'] = line.split('=')[1].strip()
                elif line.startswith('CUT_HEIGHT'):
                    temp[material]['CUT_HEIGHT'] = line.split('=')[1].strip()
                elif line.startswith('CUT_SPEED'):
                    temp[material]['CUT_SPEED'] = line.split('=')[1].strip()
                elif line.startswith('CUT_AMPS'):
                    temp[material]['CUT_AMPS'] = line.split('=')[1].strip()
                elif line.startswith('CUT_VOLTS'):
                    temp[material]['CUT_VOLTS'] = line.split('=')[1].strip()
                elif line.startswith('PAUSE_AT_END'):
                    temp[material]['PAUSE_AT_END'] = line.split('=')[1].strip()
                elif line.startswith('GAS_PRESSURE'):
                    temp[material]['GAS_PRESSURE'] = line.split('=')[1].strip()
                elif line.startswith('CUT_MODE'):
                    temp[material]['CUT_MODE'] = line.split('=')[1].strip()
            self.material_names = [f'{o}:  {temp[o]["NAME"]}' for o in temp]
            self.material_dict = dict(sorted(temp.items()))
            self.select_material(self.material_names[0][0])
        except Exception as e:
            self.error = f'{type(e).__name__} loading material file {Path(file).name}\n{e}'

    def select_material(self, material):
        self.material['nu'] = self.material_dict[material]['NUM']
        self.material['na'] = self.material_dict[material]['NAME']
        self.material['ph'] = self.material_dict[material]['PIERCE_HEIGHT']
        self.material['pd'] = self.material_dict[material]['PIERCE_DELAY']
        self.material['ch'] = self.material_dict[material]['CUT_HEIGHT']
        self.material['fr'] = self.material_dict[material]['CUT_SPEED']
        self.material['kw'] = self.material_dict[material]['KERF_WIDTH']
        self.kerf = float(self.material['kw'])
        if self.loaded_file:
            self.get_points('spot')
            self.get_points('cut')
