# malloc 5 ints, fill with i*i, print them, free
ADD a0, 20, 0
CALL malloc
ADD a3, a0, 0          ; a3 = array
ADD a4, 0, 0           ; a4 = i

fill:
BGE a4, 5, show
MUL a1, a4, a4
MUL a2, a4, 4
ADD a2, a3, a2
STORE a2, a1
ADD a4, a4, 1
JUMP fill

show:
ADD a4, 0, 0

show_loop:
BGE a4, 5, done
MUL a2, a4, 4
ADD a2, a3, a2
LOAD a2, a2            ; a2 = array[i]
ADD a1, a4, 0
LA a0, fmt
CALL printf
ADD a4, a4, 1
JUMP show_loop

done:
ADD a0, a3, 0
CALL free

.string fmt "array[%d] = %d\n"
