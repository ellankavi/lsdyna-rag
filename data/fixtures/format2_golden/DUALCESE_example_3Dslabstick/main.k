*KEYWORD
*TITLE
rate_stick_in_container
$
$===========================================================================
$ Units:
$ rho (density):  Kg/m^3
$ V   (velocity): m/s
$ P   (pressure): Pa
$ T   (temparature): K
$============================================================================
*CONTROL_TERMINATION
$   endtim    endcyc     dtmin     endeng   endmas
    15.e-6     20000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
    5.0e-7                   0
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
