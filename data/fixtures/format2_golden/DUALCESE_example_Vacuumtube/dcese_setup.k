*KEYWORD
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup the CE/SE solver 
$
*DUALCESE_CONTROL_SOLVER
$    ieqns     igeom iframeref
     Euler        3D     fixed
$        NS        3D     fixed
*DUALCESE_CONTROL_TIMESTEP
$     iddt       cfl     dtint
         2       0.9    0.0001               
*DUALCESE_CONTROL_LIMITER
$    idlmt      alfa      beta      epsr
         0       1.0       1.0      0.01
*DUALCESE_INCLUDE_MODEL
fluid_m5h.k
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
*DUALCESE_FSI_EXCLUDE
      1005
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup the boundary conditions
$
$ Prescribed inlet BC (left)
$
*DUALCESE_BOUNDARY_PRESCRIBED_SEGMENT_SET
$     ssid
        10
$   lcid_u    lcid_v    lcid_w    lcid_d    lcid_p    lcid_t
        -1        -1        -1        -1                  -1
$     sf_u      sf_v      sf_w      sf_d      sf_p      sf_t
$                                        0.98325e+5
0.98325e+5
$
$ open BCs
$
*DUALCESE_BOUNDARY_NON_REFLECTIVE_SEGMENT_SET
$     ssid
         1
         2
         3
         5
        12
$
$ bottom solid BC_7
$
*DUALCESE_BOUNDARY_SOLID_WALL_SEGMENT_SET
$     ssid
         7
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup the initial conditions for fluid
$
*DUALCESE_INITIAL
$      uic       vic       wic     rhoic       pic       tic       hic
       0.0       0.0       0.0      1.22 1.01325e5
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup fluid properties
$
*DUALCESE_PART
$      pid       mid     eosid  FSI-type MOVMSHALG
         1         4         3       IBM
*DUALCESE_MAT_GAS
$      mid        c1        c2      prnd
         4  1.458e-6     110.4      0.72
*DUALCESE_EOS_IDEAL_GAS
$    eosid        cv        cp        t0        v0
         3     719.0    1006.0
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state, time-history,  and restart data
$
*DUALCESE_D3PLOT
   density
  pressure
  velocity
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
*END
