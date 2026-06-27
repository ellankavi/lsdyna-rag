*KEYWORD
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*PART 
   bag
 503,6,5,0,0,0,0,0
*SECTION_SHELL
 6,2,0.0,0.0,0.0
 0.00035,0.00035,0.00035,0.00035
*MAT_FABRIC
$#     mid        ro        ea        eb        ec      prba      prca      prcb
         5 647.00000 2.8100E+8 2.8100E+8 2.8100E+8  0.300000  0.300000  0.300000
$#     gab       gbc       gca       cse        el       prl    lratio      damp
     0.000     0.000     0.000  1.000000     0.000     0.000  0.100000  0.050000
$#    aopt       flc       fac       ela      lnrc      form     fvopt    tsrfac
$ 3.000000     0.000  1.000000     0.000  1.000000         0     0.000     0.000
  3.000000     0.000     0.000     0.000  0.000000         0     0.000     0.000
$#      xp        yp        zp        a1        a2        a3
     0.000     0.000     0.000     0.000     0.000     0.000
$#      v1        v2        v3        d1        d2        d3      beta
  1.000000  1.000000  1.000000     0.000     0.000     0.000     0.000
$-------------------------------------------------------------------------------
*PART 
   dashpanel
 105,7,9,0,0,0,0,0
*SECTION_SHELL
 7,2,0.0,0.0,0.0
 0.00035,0.00035,0.00035,0.00035
*MAT_ELASTIC
 9,1.2e+3,1.0e+9,0.1,0.0,0.0,0.0
$-------------------------------------------------------------------------------
*CONTACT_AIRBAG_SINGLE_SURFACE
$#     cid                                                                 title
$     SSID      MSID     SSTYP     MSTYP    SBOXID    MBOXID       SPR       MPR
$#    ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr
       910         0         2
$       FS        FD        DC        VC       VDC    PENCHK        BT        DT
$#      fs        fd        dc        vc       vdc    penchk        bt        dt
  0.100000       0.0       0.0       0.0       0.0         0       0.0       0.0
$      SFS       SFM       SST       MST      SFST      SFMT       FSF       VSF
$#     sfs       sfm       sst       mst      sfst      sfmt       fsf       vsf
       0.0       0.0       0.0       0.0       0.0       0.0       0.0       0.0
$     SOFT    SOFSCL    LCIDAB    MAXPAR      EDGE     DEPTH     BSORT    FRCFRQ
$#    soft    sofscl    lcidab    maxpar     sbopt     depth     bsort    frcfrq
         2       0.0         0       0.0       0.0
$-------------------------------------------------------------------------------
*CONTROL_CONTACT
   0.10000


         2
$-------------------------------------------------------------------------------
*SET_PART_LIST
 910,0.0,0.0,0.0,0.0
 503,105
$-------------------------------------------------------------------------------
*SET_PART_LIST
 922,0.0,0.0,0.0,0.0
 503,105
$-------------------------------------------------------------------------------
*LOAD_BODY_Z
$ lcid     sf    lciddr  xc  yc  zc
  101,9.81
*LOAD_BODY_PARTS
       922
$-------------------------------------------------------------------------------
*BOUNDARY_SPC_SET
 79,0,1,1,1,1,1,1
$
$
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
         1
$                 a1                  o1
                 0.0           3.03975e5
           1000000.0           3.03975e5
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
bag_mesh5.k
*END
