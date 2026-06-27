*keyword
*TITLE
flow_over_an_inclined_ramp
$===========================================================================
$ Units:
$ rho (density):  Kg/m^3
$ V   (velocity): m/s
$ P   (pressure): Pa
$ T   (temparature): K
$============================================================================
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*CONTROL_TERMINATION
$#  endtim    endcyc     dtmin    endeng    endmas
     0.002         0     0.000     0.000     0.000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*DATABASE_BINARY_D3PLOT
$#      dt      lcdt      beam     npltc    psetid
 2.0000E-5         0         0         0         0
$#   ioopt
                                                                               0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                           10000
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*DUALCESE_MODEL
fluid_setup.k
*END
