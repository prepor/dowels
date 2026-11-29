"""Exact symmetry reduction of ring_holder.simulate, with its contact/strain/seat solvers unchanged.

For centred insertion the two arms have identical inputs: solve one and double forces (not strains).
At zero friction push/pull have identical contacts: reverse the force sign, reuse the strains.
This keeps every one of the source's 240 travel stations and all 400+ beam stations. Every mechanics worker compares a centred case live with PH.snap_summary. No coarser sampling or changed limits.
"""
import math
import numpy as np
import ring_holder as PH


def summary(model,d_barrel=PH.BARREL_D,err=0.,dt=0.,mu=.3,e=0.,E=PH.E_NOM,steps=240,travel=28.):
    rb=d_barrel/2
    y_eq,seated=PH.seat(model,rb,err,dt,E)
    end=y_eq if e==0 else y_eq+1
    ys=np.linspace(end+travel,end,steps)
    out={k:np.zeros(steps) for k in ('push','pull','eps','comp','delta')}
    peak=0;best=-1.
    sides=(1,) if e==0 else (1,-1)
    factor=2 if e==0 else 1
    for side in sides:
        for direction in (('push',) if mu==0 else ('push','pull')):
            v=np.array([0.,-1. if direction=='push' else 1.])
            for i,y in enumerate(ys):
                sol=PH.contacts(model,np.array([side*e,y]),rb,mu,v,E,dt,err)
                if sol is None:continue
                force=float(sol['N'] @ (sol['f'] @ v))*factor
                out[direction][i]+=force
                if mu==0:out['pull'][i]-=force
                tens,comp=PH.arm_strain(model,sol,dt,E)
                if tens.max()>out['eps'][i]:
                    out['eps'][i]=tens.max()
                    if tens.max()>best:best=tens.max();peak=int(np.argmax(tens))
                out['comp'][i]=max(out['comp'][i],comp.max())
                out['delta'][i]=max(out['delta'][i],sol['pen'].max())
    if seated is None:hug,pull_in,eps=0.,0.,0.
    else:
        tens,_=PH.arm_strain(model,seated,dt,E)
        hug=float(seated['N'].sum());pull_in=2*float(seated['N'] @ seated['f'][:,1]);eps=float(tens.max())
    X=model['xs'][peak]
    return dict(push_max=float(out['push'].max()),pull_max=float(out['pull'].max()),eps_max=float(out['eps'].max()),
                eps_comp_max=float(out['comp'].max()),opening_max=float(out['delta'].max()),
                peak_theta_deg=math.degrees(math.atan2(X[0],model['O'][1]-X[1])),seat_y=float(y_eq-model['O'][1]),
                seat_back_y=float(PH.rigid_seat(model,rb,0.,err)-model['O'][1]),hug_per_arm=hug,seat_pull_in=pull_in,seat_eps=eps)
