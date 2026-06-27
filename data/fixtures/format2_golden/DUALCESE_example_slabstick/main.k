*KEYWORD
*TITLE
rate_stick_JWL_eos
$===========================================================================
$ Units:
$ All variables and parameters are dimensionless.
$ (scaled by the reference (detonation CJ state) variables)
$============================================================================
$
*CONTROL_TERMINATION
$   endtim    endcyc     dtmin     endeng   endmas
      15.0     20000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
$ Handle output of state and restart data
$
*DATABASE_BINARY_D3PLOT
$  dt/cycl      lcdt      beam     npltc
    1.0e-0                   0
*DATABASE_BINARY_D3DUMP
$  dt/cycl      lcdt      beam     npltc
                                                                           10000
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*DUALCESE_MODEL
dcese_setup.k
*END
