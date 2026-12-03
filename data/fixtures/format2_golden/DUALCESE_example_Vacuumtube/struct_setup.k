*KEYWORD
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
*MAT_ELASTIC
 5,2.4e+2,5.15e+8,0.1,0.0,0.0,0.0
*MAT_ELASTIC
 9,5.0e+5,1.0e+9,0.1,0.0,0.0,0.0
*SECTION_SHELL
 6,2,0.0,0.0,0.0
 0.00035,0.00035,0.00035,0.00035
*SECTION_SHELL
 7,16,0.0,0.0,0.0
 0.002,0.002,0.002,0.002
*PART 
  flimsy
 3,6,5,0,0,0,0,0
*PART 
  flimsy
 4,6,5,0,0,0,0,0
*PART 
  flimsy
 5,6,5,0,0,0,0,0
*PART 
   nozzle
 501,7,9,0,0,0,0,0
*PART 
   table
 1005,7,9,0,0,0,0,0
$===============================================================================
*CONTACT_AUTOMATIC_GENERAL_MPP
$#     cid                                                                 title
$# iptrack   bsortfq    unused     track   initier    parmax    unused  beampart
         0         1         0        10         0  1.100000
$#    ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr
       910         0         2         2                             1         1
$#      fs        fd        dc        vc       vdc    penchk        bt        dt
                                     0.0      60.0         0       0.0       0.0
$#     sfs       sfm       sst       mst      sfst      sfmt       fsf       vsf
      1E-6      1E-6
         1
$===============================================================================
*CONTROL_CONTACT
   0.10000                             1                   1
                             1                             1

         2
$===============================================================================
*SET_PART_LIST
 910,0.0,0.0,0.0,0.0
 3,4,5,501,1005
*SET_PART_LIST
 922,0.0,0.0,0.0,0.0
 3,4,5
*LOAD_BODY_Z
$ lcid     sf    lciddr  xc  yc  zc
  101,9.81
*LOAD_BODY_PARTS
       922
*BOUNDARY_SPC_SET
79,0,1,1,1,1,1,1
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
struct_m1h.k
*END
