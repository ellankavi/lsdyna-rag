*KEYWORD
*TITLE
shock_bubble_interaction
$===========================================================================
$ Units:
$ rho (density):  Kg/m^3
$ V   (velocity): m/s
$ P   (pressure): Pa
$============================================================================
*CONTROL_TERMINATION
$   endtim    endcyc     dtmin     endeng   endmas
    6.0e-4     20000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
    5.0e-5                   0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                           10000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*DUALCESE_MODEL
fluid_setup.k
*END
