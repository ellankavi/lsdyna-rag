*KEYWORD
*TITLE
struct_shell
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
*PART
  solid
$      PID     SECID       MID     EOSID      HGID      GRAV    ADPOPT      TMID
        11         6         5         0         1
*SECTION_SOLID
         6         1
*MAT_ELASTIC
 5,1.0e+4,2.0e+11,0.1,0.0,0.0,0.0
*HOURGLASS
         1         4    
$-------------------------------------------------------------------------------
*CONTROL_CONTACT
   0.10000


         2
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
struct_mesh1.k
*CONTROL_STRUCTURED
*END
