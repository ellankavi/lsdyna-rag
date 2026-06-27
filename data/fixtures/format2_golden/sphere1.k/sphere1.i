sphere1.k

c  no velocity
c  no contact
c  spc system should be 0 (not 1)
c  no failure strain

dn3d kw93
term 0.6 plti .1 prti 10. 

mat 1 20  ro 7.83e-6 e 200 pr .3 endmat 
mat 2 24 shell thick 2.5 ro 7.83e-6 e 200 pr .3 
 npts 5 eps 0. .08 .16 .4 99. es .207 .25 .275 .29 .3 endmat
sd 1 sp 0 0 0 38
c **************** part 1 mat 1 ************* ball
start
1 5 13 17;
1 5 13 17;
1 5 13 17;
-20 -20 20 20
-20 -20 20 20
-20 -20 20 20
di 1 2 0 3 4; 1 2 0 3 4;;
di 1 2 0 3 4;;1 2 0 3 4;
di ;1 2 0 3 4;1 2 0 3 4;
sfi -1 -4; -1 -4; -1 -4;sd 1
coor 1 mz 12.6; lrep 1;
mate 1
end
c *************** part 2 mat 2 *********** plate
start
1 31;
1 31;
-1;
-76 76
-76 76
-25.425
spci -1 -2 ; -1 -2 ; ; 0 111111
c b 1 1 1 2 1 1 111111
c b 1 1 1 1 2 1 111111
c b 1 2 1 2 2 1 111111
c b 2 1 1 2 2 1 111111 
mate 2
end

batch
end
tp .001
cont
end
