# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Proper edge–face crossing screen adapted from Wave 64 plane-study.py."""

from collections import defaultdict
from itertools import product
import math


def surface_pair_screen(points,faces,report_limit=12):
    size=.005
    data=[]
    bins=defaultdict(list)

    def subtract(a,b):
        return tuple(x-y for x,y in zip(a,b))

    def cross(a,b):
        return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])

    def dot(a,b):
        return sum(x*y for x,y in zip(a,b))

    def pierces(p,q,t):
        a,e1,e2=t
        ray=subtract(q,p)
        normal=cross(ray,e2)
        denom=dot(e1,normal)
        if abs(denom)<1e-14:
            return False
        d=subtract(p,a)
        u=dot(d,normal)/denom
        if not -1e-7<=u<=1+1e-7:
            return False
        e=cross(d,e1)
        v=dot(ray,e)/denom
        s=dot(e2,e)/denom
        return -1e-7<=v and u+v<=1+1e-7 and 1e-7<s<1-1e-7

    results=[]
    candidate_pairs=0
    for key,tri in enumerate(faces):
        vertices=tuple(points[i] for i in tri)
        minimum=tuple(min(v[i] for v in vertices) for i in range(3))
        maximum=tuple(max(v[i] for v in vertices) for i in range(3))
        local_bins=list(product(*(range(math.floor(first/size),math.floor(last/size)+1) for first,last in zip(minimum,maximum))))
        found=set(i for bin in local_bins for i in bins[bin])
        v,u,w=vertices
        shape=(v,subtract(u,v),subtract(w,v))
        face_set=set(tri)
        for i in found:
            past,rest,lower,upper,record=data[i]
            if face_set & past or any(a>d or c>b for a,b,c,d in zip(minimum,maximum,lower,upper)):
                continue
            candidate_pairs+=1
            if (any(pierces(p,q,record) for p,q in zip(vertices,vertices[1:]+vertices[:1]))
                or any(pierces(p,q,shape) for p,q in zip(rest,rest[1:]+rest[:1]))):
                results.append({"triangles":[i,key],"triangleVertices":[rest,vertices]})
        data.append((face_set,vertices,minimum,maximum,shape))
        for bin in local_bins:
            bins[bin].append(key)
    return {"triangleCount":len(faces),"testedPairs":candidate_pairs,
            "crossingPairs":len(results),"firstCrossings":results[:report_limit]}
