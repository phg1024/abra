"""Continuous translation test in the screw frame, including nonconvex parts.
For every pair of opposing triangles with positive projected overlap, the
difference of their plane heights is affine over the overlap. Its minimum
occurs at a polygon vertex. Hence this checks ALL travel down from above,
including overhangs and paths which are clear only at the final position.
"""
import numpy as np
import shapely as S

def skin(m,sign):
    mesh=m.to_mesh64()
    t=mesh.vert_properties[mesh.tri_verts,:3]
    n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    good=n[:,2]*sign>1e-9
    n=n[good]; t=t[good]
    n/=n[:,2,None]
    planes=np.column_stack([-n[:,:2],(n*t[:,0]).sum(axis=1)])
    return S.polygons(t[:,:,:2]),planes,t[:,:,2]

def travel(upper,lower):
    assert not upper.is_empty() and not lower.is_empty()
    a,pa,za=skin(upper,-1)
    b,pb,zb=skin(lower,1)
    i,j=S.STRtree(b).query(a)
    assert len(a) and len(b)
    gap,where=float('inf'),None
    for k in range(0,len(i),15000):
        u,v=i[k:k+15000],j[k:k+15000]
        ok=za[u].min(axis=1)-zb[v].max(axis=1)<gap
        u,v=u[ok],v[ok]
        if not len(u): continue
        poly=S.intersection(a[u],b[v])
        mask=S.area(poly)>1.e-9
        if not np.any(mask):
            continue
        xy,ind=S.get_coordinates(poly[mask],return_index=True)
        delta=(pa[u[mask]]-pb[v[mask]])[ind]
        height=delta[:,2]+(delta[:,:2]*xy).sum(axis=1)
        idx=height.argmin()
        if height[idx]<gap:
            gap=float(height[idx])
            where=xy[idx].round(4).tolist()
    return dict(min_axial_mm=round(gap,6) if where is not None else None,
                disjoint_projections=where is None,witness_xy=where,
                candidate_pairs=len(i),pass_continuous=gap>=-1.e-5)
