# sum 1..N, N=10, result in a1 (55)
ADD a0, 10, 0
ADD a1, 0, 0
ADD a2, 1, 0

loop:
BGT a2, a0, done
ADD a1, a1, a2
ADD a2, a2, 1
JUMP loop

done:
LA a0, msg
CALL printf

.string msg "1 + 2 + ... + 10 = %d\n"
