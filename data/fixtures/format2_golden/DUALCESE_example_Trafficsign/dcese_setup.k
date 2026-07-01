*KEYWORD
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*DUALCESE_CONTROL_SOLVER
$    ieqns     igeom iframeref
     Euler        3D     fixed
*DUALCESE_CONTROL_TIMESTEP
$     iddt       cfl     dtint
         2       0.9    0.0001               
*DUALCESE_CONTROL_LIMITER
$    idlmt      alfa      beta      epsr
         0       2.0       1.0       .01
*DUALCESE_INCLUDE_MODEL
fluid_mesh3.k
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup the boundary conditions for fluid
$
$ Prescribed inlet BC (left)
$
*DUALCESE_BOUNDARY_PRESCRIBED_SEGMENT_SET
$     ssid
         1
$   lcid_u    lcid_v    lcid_w    lcid_d    lcid_p    lcid_t
       131        -1        -1                            -1
$     sf_u      sf_v      sf_w      sf_d      sf_p      sf_t
1.01.222.51988e+5
$
$ open BCs
$
*DUALCESE_BOUNDARY_NON_REFLECTIVE_SEGMENT_SET
$     ssid
         2
         3
         5
        10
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
         5         4         3       IBM
*DUALCESE_MAT_GAS
$      mid        c1        c2      prnd
         4  1.458e-6     110.4      0.72
*DUALCESE_EOS_IDEAL_GAS
$    eosid        cv        cp        t0        v0
         3     713.5    1001.5
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DUALCESE_D3PLOT
   density
  pressure
  velocity
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
*END
