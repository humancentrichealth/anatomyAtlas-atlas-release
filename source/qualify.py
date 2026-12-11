# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Bind independently measured physical-centroid qualifications to native descriptors."""
import json


def qualify(sections, roles, centroid_readback):
    independent=json.loads(centroid_readback.read_bytes())
    if set(independent)!={role for role,_ in roles.values()}:
        raise ValueError("Independent centroid replay has unexpected target coverage")
    evidence={}
    for name,(role,plane) in roles.items():
        native=sections[name]
        result=independent[role]
        groups=result['connectedPositiveCapGroups']
        if (result['leafSha256']!=native['source']['sha256'] or tuple(result['plane'])!=plane
                or result['rawLumenTriangles']!=native['lumenTriangles'] or result['rawTissueTriangles']!=native['wallTriangles']
                or len(groups)!=1 or len(result['closedNativeContourAreasMm2'])!=1):
            raise ValueError(f"Independent centroid replay differs from the selected native cut at {name}")
        count=groups[0]['exactContourCentroids']
        if not 350<=count<=native['lumenTriangles'] or native['wallTriangles']<200:
            raise ValueError(f"Physical native pick is below floor at {name}")
        evidence[name]={'member':'outputs/sections/'+name+'.json',
                        'targetIri':native['pickIris']['2'],'descriptor':native['descriptor'],
                        'exactSource':native['source'],'physicalPlaneABCD':plane,
                        'signedCapTriangles':native['lumenTriangles'],'qualifiedPhysicalContourCentroids':count,
                        'wallTriangles':native['wallTriangles'],'excludedBoundaryTriangles':native['lumenTriangles']-count}
    return evidence
