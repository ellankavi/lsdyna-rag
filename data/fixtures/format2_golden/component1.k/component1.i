component analysis run1
c  NOTE:  LS-INGRID defines segment set incorrectly for *INTERFACE_COMPONENT (version 3.5a)
c         Must manually remove the segment number (not used for keyword input)

dn3d kw93 c v93  
term 0.401e-2 plti 1.e-3
hgenergy on
gmprt glstat 1e-4 ;

dhqt 5 dhgq .05
mat 1 type 1  e 2.0e12 pr 0.3 ro 7.8 endmat
c  add 2nd material for improved postprocessing
mat 2 type 1  e 2.0e12 pr 0.3 ro 7.8 endmat

lcd 1 2
0 0
1e-2 1000e6


start
1 5 7 13;
1 5 7 13;
1 5;
c 0 5 7 13
c  make longer
0 10 14 26
0 5 7 13
0 5
b 1 1 1 1 4 2  111000
c  load entire top face
pri ; ; -2 ;  1 1   0 0 -1
c pr 3 2 2 4 3 2  1  1  0 0 -1
c isi -3 4 ; -2 -3 ; ; surf1
is 3 2 1 4 2 2  surf1
is 3 2 1 3 3 2  surf1
is 3 3 1 4 3 2  surf1
mate 1
mti 3 4 ; 2 3 ; ; 2
end
batch
end
cont
end
