*KEYWORD
*TITLE
2d_shock_wave_wedge_interaction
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
      0.01    200000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
     1.e-4                   0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                           10000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
struct_setup.k
$
*DUALCESE_MODEL
dcese_setup.k
*END
