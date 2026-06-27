$# LS-DYNA Keyword file created by LS-PrePost 3.2 - 19Dec2012(07:00)
$# Created on Feb-25-2013 (14:18:09)
*KEYWORD  
*include
mesh.k
*CONTROL_TERMINATION
$#  endtim    endcyc     dtmin    endeng    endmas
    &T_end
*CONTROL_TIMESTEP
$#  dtinit    tssfac      isdo    tslimt     dt2ms      lctm     erode     ms1st
     0.000  0.900000         0     0.000                   2         0         0
$#  dt2msf   dt2mslc     imscl    unused    unused     rmscl
     0.000         0         0         0         0     0.000 
*DATABASE_BINARY_D3PLOT
$#      dt      lcdt      beam     npltc    psetid
                                                                        &dt_plot
*LOAD_BODY_z
$#    lcid        sf    lciddr        xc        yc        zc       cid
         1         1        
*PART
$#   title
                                                                                
$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid
         1         1         1         0         0         0         0         0
*SECTION_SOLID
$#   secid    elform       aet
         1         1         0
*MAT_RIGID
$#     mid        ro         e        pr         n    couple         m     alias
         1&rho_struc  &E_struc &nu_struc     0.000     0.000     0.000          
$#     cmo      con1      con2
     0.000         0         0
$# lco or a1      a2        a3        v1        v2        v3
     0.000     0.000     0.000     0.000     0.000     0.000
*PART
$#   title
                                                                                
$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid
         2         1         2         0         0         0         0         0
*MAT_RIGID
$#     mid        ro         e        pr         n    couple         m     alias
         2&rho_struc  &E_struc &nu_struc     0.000     0.000     0.000         
$#     cmo      con1      con2
  1.000000         7         7
$# lco or a1      a2        a3        v1        v2        v3
     0.000     0.000     0.000     0.000     0.000     0.000
*MAT_RIGID
$#     mid        ro         e        pr         n    couple         m     alias
         3&rho_struc  &E_struc &nu_struc     0.000     0.000     0.000         
$#     cmo      con1      con2
  1.000000         7         7
$# lco or a1      a2        a3        v1        v2        v3
     0.000     0.000     0.000     0.000     0.000     0.000
*PART
$#   title
                                                                                
$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid
         3         1         2         0         0         0         0         0
*DEFINE_CURVE
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp
         1         0  1.000000  1.000000     0.000     0.000         0
$#      a1        o1
               0.000            9810.000
           1000.0000            9810.000
*DEFINE_CURVE
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp
         2         0  1.000000  1.000000     0.000     0.000         0
$#      a1        o1
               0.000           &dt_struc
           1000.0000           &dt_struc
*END
