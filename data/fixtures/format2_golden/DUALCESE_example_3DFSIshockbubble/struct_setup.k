*KEYWORD
*TITLE
struct_solid
$
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*PART
  thick_board
$      PID     SECID       MID     EOSID      HGID      GRAV    ADPOPT      TMID
        11         6         5         0         1
*SECTION_SOLID
         6         1
$
*MAT_ELASTIC
 5,1.4e+3,4.15e+11,0.1,0.0,0.0,0.0
*HOURGLASS
         1         4    
$-------------------------------------------------------------------------------
*CONTROL_CONTACT
   0.10000


         2
*BOUNDARY_SPC_SET
79,0,1,1,1,1,1,1
$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
$
*INCLUDE
struct_mesh1.k
*CONTROL_STRUCTURED
*END
