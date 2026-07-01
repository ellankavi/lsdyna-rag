*KEYWORD
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*DUALCESE_CONTROL_SOLVER
$    ieqns     igeom iframeref
     Euler        2D     fixed
*DUALCESE_CONTROL_TIMESTEP
$     iddt       cfl     dtint
         1       0.5    0.0001               
*DUALCESE_CONTROL_LIMITER
$    idlmt      alfa      beta      epsr
         0        5.       1.0       .01
*DUALCESE_INCLUDE_MODEL
dcese_mesh1.k
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup the boundary conditions for fluid
$
*DUALCESE_BOUNDARY_PRESCRIBED_SEGMENT_SET
$     ssid
         1
$   lcid_u    lcid_v    lcid_w    lcid_d    lcid_p    lcid_t
        -1
$     sf_u      sf_v      sf_w      sf_d      sf_p      sf_t
 1.50572e2       0.0       0.0   1.85673 1.83039e5
$
*DUALCESE_BOUNDARY_NON_REFLECTIVE_SEGMENT_SET
$     ssid
         2
$
*DUALCESE_BOUNDARY_SOLID_WALL_SEGMENT_SET
$     ssid
         3
         5
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup the initial conditions for fluid
$
*DUALCESE_INITIAL
$      uic       vic       wic     rhoic       pic       tic
       0.0       0.0       0.0     1.225 1.01325e5
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Setup fluid properties
$
*DUALCESE_PART
$      pid       mid     eosid  FSI-type MOVMSHALG
         1         7         5       IBM
*DUALCESE_MAT_GAS
$      mid        c1        c2      prnd
         7  1.458e-6     110.4      0.72
*DUALCESE_EOS_IDEAL_GAS
$    eosid        cv        cp
         5     717.5    1004.5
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
