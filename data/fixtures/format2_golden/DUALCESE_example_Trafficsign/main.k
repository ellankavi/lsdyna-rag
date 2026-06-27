*KEYWORD
*TITLE
traffic_sign_vibration
$===========================================================================
$ Units:
$ rho (density):  Kg/m^3
$ V   (velocity): m/s
$ P   (pressure): Pa
$ T   (temperature): K
$============================================================================
*CONTROL_TERMINATION
$   endtim    endcyc     dtmin     endeng   endmas
       0.2     20000
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Define the load curves
$
*DEFINE_CURVE
$     lcid      sidr       sfa       sfo      offa      offo    dattyp
       101
$                 a1                  o1
                 0.0                 1.0
           1000000.0                 1.0
*DEFINE_CURVE
$     lcid      sidr       sfa       sfo      offa      offo    dattyp
       131
$                 a1                  o1
               0.000               0.000
               0.010               100.0
               0.030               200.0
               0.080               200.0
               0.100                 0.0
               0.160                 0.0
               0.180               150.0
               0.205                 0.0
               0.265                 0.0
               0.280               150.0
               0.330               150.0
               0.350                 0.0
               0.420                 0.0
               0.450               150.0
           1000000.0               150.0
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
    5.0e-3                   0
$    5.0e-4                   0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                            5000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
struct_setup.k
$
*DUALCESE_MODEL
dcese_setup.k
*END
