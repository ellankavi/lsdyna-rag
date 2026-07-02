*KEYWORD
*INCLUDE
struct_mesh.k
$ Time step control for structure side
*CONTROL_TIMESTEP
$#  dtinit    tssfac      isdo    tslimt     dt2ms      lctm     erode     ms1st
 1.0000E-7     0.900         0     0.000     0.000                   0         0
$#  dt2msf   dt2mslc     imscl    unused    unused     rmscl     
     0.000         0         0                         0.000
*DEFINE_CURVE_TITLE
minimum_time
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp      
         2         0     1.000     1.000     0.000     0.000         0
$#                a1                  o1  
               0.000        1.000000e-07
          100.000000        1.000000e-07
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
*PART
$#                                                                         title
Bullet_part
$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid
         2         2         1         0         0         0         0         0
*SECTION_SHELL_TITLE
bullet_motion
$#   secid    elform      shrf       nip     propt   qr/irid     icomp     setyp
         2        12  1.000000         2         1         0         0         1
$#      t1        t2        t3        t4      nloc     marea      idof    edgset
  1.000000  1.000000  1.000000  1.000000     0.000     0.000     0.000         0
*MAT_RIGID_TITLE
bullet_material
$#     mid        ro         e        pr         n    couple         m     alias
         1    7850.0  2.10E+11     0.200     0.000     0.000     0.000          
$#     cmo      con1      con2    
     1.000        5.        7.
$#lco or a1        a2        a3        v1        v2        v3  
     0.000     0.000     0.000     0.000     0.000     0.000
$#                                                                         title
*BOUNDARY_PRESCRIBED_MOTION_RIGID_ID
$#      id                                                               heading
1bullet_part
$#     pid       dof       vad      lcid        sf       vid     death     birth
         2         1         0         3  1.000000         01.0000E+28     0.000
*DEFINE_CURVE
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp      
         3         0   1.00E-6       1.0     0.000     0.000         0
$#                a1                  o1  
                 0.0                 0.0
                 1.0               340.0
                 2.0               500.0
                 5.0              1000.0
                 7.5              1250.0
                10.0              1500.0
             1.0e+05              1500.0
$
*end
