*KEYWORD
*TITLE
3_Flimsy_parallel_1
$
$===========================================================================
$ Units:
$ rho (density):  Kg/m^3
$ V   (velocity): m/s
$ P   (pressure): Pa
$ T   (temperature): K
$============================================================================
*CONTROL_TERMINATION
$   endtim    endcyc     dtmin     endeng   endmas
      0.07     60000
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Define the load curves
$
*DEFINE_CURVE
$     lcid      sidr       sfa       sfo      offa      offo    dattyp
         1
$                 a1                  o1
                 0.0                 1.0
$           1000000.0                 1.0
                10.0                 1.0
*DEFINE_CURVE
$     lcid      sidr       sfa       sfo      offa      offo    dattyp
         2
$                 a1                  o1
                 0.0                 0.0
$           1000000.0                 0.0
                10.0                 0.0
*DEFINE_CURVE
$     lcid      sidr       sfa       sfo      offa      offo    dattyp
       101
$                 a1                  o1
                 0.0                 1.0
           1000000.0                 1.0
$
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state, time-history,  and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
  0.1e-2                  0
$  0.4e-3                  0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                           30000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
struct_setup.k
$struc.k
$
*DUALCESE_MODEL
dcese_setup.k
*END
