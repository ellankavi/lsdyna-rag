*KEYWORD
*TITLE
cavitation_in_3D_nozzle
$
*CONTROL_TERMINATION
$   endtim    endcyc     dtmin     endeng   endmas
    0.0005     20000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
    1.0e-6                   0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                           10000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$*INCLUDE
*DUALCESE_MODEL
fluid_setup.k
*END
