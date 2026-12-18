"""Validate surveyed curb/fixture annotations and bake independent art-only curb faces."""
import argparse
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely import LineString, Point, Polygon, box, constrained_delaunay_triangles, union_all

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'data/city-surveys/shibuya-scramble/street-fixtures'
WEB = ROOT / 'web/previews/shibuya-scramble'
DISPLAY_HEIGHT = .11  # authored preview default, never written to source height_m
DEFAULT_RAMP_DEPTH = 1.8
EPS = .075


def polygons(g):
    if g.geom_type == 'Polygon':
        if not g.is_empty and g.area > 1e-7:
            yield g
    else:
        for p in getattr(g,'geoms',()):
            yield from polygons(p)


def geom(row):
    g = row['geometry']
    if g['type']=='Point':
        return Point(g['coordinates'])
    if g['type']=='LineString':
        return LineString(g['coordinates'])
    raise ValueError(g['type'])


def verify(layout,curbs,fixtures,svg):
    bounds=box(*layout['bounds'])
    crossings={m['name']:Polygon([m['points'][i] for i in [0,1,3,2]]) for m in layout['marks']}
    def validate_markup(root):
        valid={'svg','text','rect','line','polyline','polygon','circle','path','g','title','desc'}
        for elem in root.iter():
            assert elem.tag.split('}')[-1] in valid, elem.tag
            for key,value in elem.attrib.items():
                assert not re.search(r'(^|\})(on\w+|href)$',key,re.I)
                assert not re.search(r'url\s*\(|javascript:|expression\s*\(',value,re.I)
    root=ET.fromstring(svg)
    validate_markup(root)
    placed=curbs['segments']+fixtures['fixtures']
    pending=fixtures['needs_verification']
    ids=[r['id'] for r in placed+pending]
    assert len(ids)==len(set(ids))
    inner=union_all(list(crossings.values())).buffer(-.03)
    for r in placed:
        assert r['type'] and r['source'] and r['confidence'] in {'已核实','近似'}
        g=geom(r)
        assert g.is_valid and bounds.covers(g)
        if r['type'] in {'normal_curb','guardrail_segment'}:
            assert not g.intersects(inner),r['id']
    assert set(r['id'] for r in placed)=={e.attrib['data-id'] for e in root.iter() if 'data-id' in e.attrib}
    assert all(r['geometry'] is None for r in pending)
    ramp_records={r['id']:r for r in curbs['segments'] if r['type'] in {'curb_ramp','flush_entry'}}
    assert {r['crosswalk'] for r in curbs['crosswalk_endpoints_coverage']}==set(crossings)
    used=set()
    for cover in curbs['crosswalk_endpoints_coverage']:
        mark=next(m for m in layout['marks'] if m['name']==cover['crosswalk'])
        for j,endpoint in enumerate(['end1_id','end2_id']):
            ident=cover[endpoint]
            assert ident not in used
            used.add(ident)
            row=ramp_records[ident]
            side=LineString(mark['points'][2*j:2*j+2])
            assert side.hausdorff_distance(geom(row)) < .12,(ident,side.hausdorff_distance(geom(row)))
    return placed,pending,used


def build(layout, curbs, fixtures, svg):
    placed,pending,verified_ends=verify(layout,curbs,fixtures,svg)
    sidewalk=union_all([Polygon(r[0],r[1:]) for r in layout['walkways']])
    curb_vertical=[]
    ramp_zones=[]
    ramp_profiles=[]
    ramp_preview=[]
    def emit(dst, xz, y):
        dst.extend(round(v,4) for v in (xz[0],y,xz[1]))
    def triangulated(dst,g,fn):
        for component in polygons(g):
            for tri in polygons(constrained_delaunay_triangles(component)):
                xyz=list(tri.exterior.coords)[:-1]
                if not tri.exterior.is_ccw:
                    xyz.reverse()
                # XZ reverses the winding relative to a Y-up top.
                for p in reversed(xyz):
                    emit(dst,p,fn(p))
    for r in curbs['segments']:
        kind=r['type']
        coords=r['geometry']['coordinates']
        for a,b in zip(coords,coords[1:]):
            dx,dz=b[0]-a[0],b[1]-a[1]
            length=math.hypot(dx,dz)
            if length<.001:
                continue
            t=(dx/length,dz/length); n=(-t[1],t[0])
            def sample(delta):
                return Point((a[0]+b[0])*.5+n[0]*delta,(a[1]+b[1])*.5+n[1]*delta)
            plus,minus=(sidewalk.covers(sample(.33)),sidewalk.covers(sample(-.33)))
            assert plus!=minus,r['id']
            if minus:
                n=(-n[0],-n[1])
            if kind=='normal_curb':
                for p,y in [(a,0.),(b,0.),(b,DISPLAY_HEIGHT),(a,0.),(b,DISPLAY_HEIGHT),(a,DISPLAY_HEIGHT)]:
                    emit(curb_vertical,p,y)
            else:
                def off(p,x,y):return (p[0]+x*t[0]+y*n[0],p[1]+x*t[1]+y*n[1])
                g=sidewalk.intersection(Polygon([off(a,-.036,-EPS),off(b,.036,-EPS),
                     off(b,.036,DEFAULT_RAMP_DEPTH),off(a,-.036,DEFAULT_RAMP_DEPTH)]))
                assert g.area>.3,r['id']
                def f(p,a=a,n=n):
                    return DISPLAY_HEIGHT*min(1.,max(0.,((p[0]-a[0])*n[0]+(p[1]-a[1])*n[1])/DEFAULT_RAMP_DEPTH))
                if ramp_zones:
                    g=g.difference(union_all(ramp_zones))
                triangulated(ramp_preview,g,f)
                ramp_zones.append(g)
                ramp_profiles.append((g,f))
    flat=[]
    flat_shape=sidewalk.difference(union_all(ramp_zones))
    triangulated(flat,flat_shape,lambda _: DISPLAY_HEIGHT)
    # Close the tiny vertical returns where ramp sides meet raised paving.
    # Do not bridge over a ramp mouth; if it faces only road, close down to Y=0.
    for g,f in ramp_profiles:
        for component in polygons(g):
            for ring in [component.exterior,*component.interiors]:
                coords=list(ring.coords)
                for a,b in zip(coords,coords[1:]):
                    mx,mz=(a[0]+b[0])*.5,(a[1]+b[1])*.5
                    dx,dz=b[0]-a[0],b[1]-a[1]
                    length=math.hypot(dx,dz)
                    if length<.0001:
                        continue
                    n=(-dz/length,dx/length)
                    probes=[Point(mx+n[0]*eps,mz+n[1]*eps) for eps in [-.011,.011]]
                    other=next((p for p in probes if not g.covers(p)),None)
                    if other is None:
                        continue
                    if flat_shape.covers(other):
                        other_height=lambda _: DISPLAY_HEIGHT
                    elif not sidewalk.covers(other):
                        other_height=lambda _: 0.
                    else:
                        other_height=next((q for r,q in ramp_profiles if r is not g and r.covers(other)),f)
                    lo,hi=f(a),f(b)
                    a2,b2=other_height(a),other_height(b)
                    if max(abs(lo-a2),abs(hi-b2))<.001:
                        continue
                    for p,y in [(a,lo),(b,hi),(b,b2),(a,lo),(b,b2),(a,a2)]:
                        emit(curb_vertical,p,y)
    return dict(schema='shibuya-street-curb-preview/1',design_height_m=DISPLAY_HEIGHT,ramp_depth_m=DEFAULT_RAMP_DEPTH,
        curb_count=len(curbs['segments']),crosswalk_endpoints=sorted(verified_ends),
        source_observed_heights=sum(r['height_m'] is not None for r in curbs['segments']),
        pending_count=len(pending),flat_walkway_vertices=flat,ramp_vertices=ramp_preview,curb_face_vertices=curb_vertical)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=WEB/'street_curb_preview_geometry.json')
    a=ap.parse_args()
    load=lambda f:json.loads(f.read_text())
    result=build(load(WEB/'scramble_source_layout.json'),load(SOURCE/'curb_segments.json'),
           load(SOURCE/'street_fixtures.json'),(SOURCE/'street_fixtures_overlay.svg').read_text())
    a.out.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    print('curbs',result['curb_count'],'crossings',len(result['crosswalk_endpoints']),'triangles',
          [len(result[k])//9 for k in ('flat_walkway_vertices','ramp_vertices','curb_face_vertices')])


if __name__=='__main__':
    main()
