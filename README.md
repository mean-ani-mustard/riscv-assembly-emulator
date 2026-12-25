# RISC-V-like Assembly Emulator

[![tests](https://github.com/mean-ani-mustard/riscv-assembly-emulator/actions/workflows/tests.yml/badge.svg)](https://github.com/mean-ani-mustard/riscv-assembly-emulator/actions/workflows/tests.yml)

An emulator for a simplified, RISC-V-inspired assembly language, written in pure Python with no dependencies. It began as a bonus assignment for a university Programming Paradigms course.

- 32-bit signed integer registers `a0`, `a1`, … (as many as a program uses), plus `zero` and `sp`
- `ADD` `SUB` `MUL` `DIV`, the branches `BLT` `BLE` `BEQ` `BNE` `BGT` `BGE`, `JUMP`, `CALL`/`RET` by label or through a pointer, `LOAD`/`STORE` and `LA`
- Byte-addressed memory with a data section, a downward-growing stack and a heap
- Built-in `printf` (`%d` `%x` `%c` `%s`), `strlen`, `malloc`, `realloc` and `free`
- Parse errors that name the line, a `--trace` mode that prints every step, and a `--max-steps` limit (1,000,000 by default) that stops runaway loops

```asm
# examples/hello.asm
main:
    LA   a0, msg
    CALL printf
.string msg "Hello, world!\n"
```

## Quick start

Requires Python 3.10 or newer; there is nothing to install.

```bash
python3 -m emulator.cli examples/gcd.asm             # gcd(1071, 462) = 21
python3 -m emulator.cli examples/sum_loop.asm --trace
python3 -m unittest discover -s tests
```

| Folder | Contents |
|--------|----------|
| `emulator/` | parser, CPU, memory and built-in functions |
| `examples/` | sample programs, from hello world to a heap-allocated array |
| `tests/` | unittest suite covering every instruction, built-in and example |

The full language reference below is in Georgian.

---
# დავალების აღწერა

- ასემბლერის ემულატორი

ეს დავალება მოიცავს RISC-V ასემბლი ენის ემულატორის იმპლემენტაციას. ის უნდა უზრუნველყოფდეს:

- მთელი რიცხვების გამოყენებას (წილადებს არ ვეხებით)
- 4 ბაიტიანი რეგისტრების გამოყენებას სახელებით a0, a1, a2, … ასეთი რეგისტრების რაოდენობა შეზღუდული არ არის
- სპეციალური რეგისტრებს
  - SP რომელიც გამოიყენება პროცესისთვის გამოყოფილი სტეკის მენეჯმენტი
- ALU არითმეტიკული ოპერაციები +, -, *, / რომლებიც მხოლოდ მთელ რიცხვებზე მუშაობენ
- ბრენჩ ინსტრუქციები BLT, BLE, BEQ, BNE, BGT, BGE რომელიც ადარებს გადაცემულ ორ მნიშვნელობას ერთმანეთს (რეგისტრი ან კონსტანტა) პირობის წარმატებით შესრულების შემთხვევაში გადავა მითითებულ მისამართზე
- JUMP ინსტრუქცია რომელიც მითითებულ მისამართზე გადავა
- CALL ინსტრუქცია რომლის საშუალებითაც ფუნქციის გამოძახება მოხდება ან მისი სახელით ან მასზე მიმთითებლით
- LOAD ინსტრუქცია რომელიც მეხსიერებიდან მნიშვნელობას გადმოწერს რეგისტრში
- STORE ინსტრუქცია რომელიც რეგისტრის ან კონსტანტის მნიშვნელობას ჩაწერს მეხსიერებაში

კარგი იქნება თუ ემულატორში ჩაშენებული იქნება რამოდენიმე ფუნქცია სტანდარტული ბიბლიოთეკიდან, მაგალითად printf, strlen, malloc/realloc/free მარტივი იმპლემენტაციებით.

გაითვალისწინეთ რომ ერთ ინსტრუქციაში უნდა ხდებოდეს ALU, LOAD, STORE ტიპის ბრძანებებიდან მხოლოდ ერთი.

---

ეს არის გამარტივებული ასემბლერული ენის ემულატორი. ეს არ არის ნამდვილი RISC-V. იყენებს განსხვავებულ მნემონიკებს (მაგ. **ADD**/**LOAD**/**STORE** ნაცვლად add/lw/sw) და გააჩნია მხოლოდ **zero**, **sp**, და **a0–aN** რეგისტრები.

---

## მონაცემთა მოდელი

- მხოლოდ **მთელი რიცხვები** (32-ბიტიანი signed). არ აქვს float-ები.
- **რეგისტრები:** `zero` (ყოველთვის 0), `sp` (stack pointer), `a0`, `a1`, `a2`, ... (იქმნება მოთხოვნისამებრ). რეგისტრის სახელში დიდი და პატარა ასოები არ განსხვავდება, ხოლო `a01` იგივეა, რაც `a1`.
- ყოველი არითმეტიკული ოპერაციის შემდეგ, მნიშვნელობები იზღუდება 32-ბიტიანად `wrap32()` ფუნქციის მეშვეობით.

## მეხსიერება (Memory)

- **Byte-addressed;** მინიმალური ერთეულია word (4-ბაიტიანი) **LOAD**/**STORE**.
- **Stack:**  **SP** იწყება ზედა ნაწილიდან და მოძრაობს ქვემოთ.
- **Heap:** გამოიყენება ჩაშენებული ფუნქციებისთვის: **malloc** / **realloc** / **free**.
- **Data:** აქ ინახება `.string` / `.word` დირექტივების მონაცემები.

## ინსტრუქციები

| Kind    | Mnemonic | აღწერა |
|--------|----------|--------|
| **ALU** | ADD, SUB, MUL, DIV | `dst, x, y` — dst = x op y (x,y = რეგისტრი ან კონსტანტა). DIV ამრგვალებს ნულისკენ; ნულზე გაყოფა არაა შესაძლებელი. |
| **Branch** | BLT, BLE, BEQ, BNE, BGT, BGE | `x, y, target` — თუ პირობა სრულდება, გადადის მისამართზე (label ან რიცხვით ჩაწერილი მისამართი). |
| **Control** | JUMP, CALL, RET | JUMP/CALL: target = label ან რეგისტრი. CALL ინახავს დასაბრუნებელ მისამართს სტეკზე; RET ამოკითხავს მას. |
| **Memory** | LOAD, STORE | LOAD dst, addr; STORE addr, value. |
| **Pseudo** | LA | Load address: `LA dst, label` — dst = ლეიბლის მისამართი. |

**Program counter:** თითოეული ინსტრუქცია იკავებს 4 ბაიტს; ინსტრუქციის ინდექსი `i` შეესაბამება მისამართს `i*4`. Branch-ების, jump-ების და call-ების სამიზნეები (targets) იღებენ როგორც label-ებს, ისე რიცხვით მისამართებს.

**დაწყება და დასრულება:** შესრულება იწყება `main` ლეიბლიდან (თუ ის არ არის განსაზღვრული — პირველი ინსტრუქციიდან). პროგრამა სრულდება, როცა PC ბოლო ინსტრუქციის შემდეგ მისამართზე გადავა, ან როცა `main`-ში `RET` შესრულდება. თუ პროგრამა `--max-steps`-ით მითითებულზე (ნაგულისხმევად 1 000 000) მეტ ინსტრუქციას შეასრულებს, ემულატორი მას **ExecutionError**-ით აჩერებს, ასე რომ უსასრულო ციკლი ემულატორს არ გაჭედავს.

## ასემბლერის სინტაქსი

- თითო ხაზზე ერთი ინსტრუქცია.
- **კომენტარები:** `#` ან `;`.
- **ლეიბლები:** `loop:` ხაზის დასაწყისში (ან ინსტრუქციის წინ). ლეიბლის სახელი შედგება ლათინური ასოებისგან, ციფრებისა და `_`-ისგან და არ იწყება ციფრით. ლეიბლის სახელად ვერ გამოიყენებთ რეგისტრის (`a1`, `sp`) ან ჩაშენებული ფუნქციის (`printf`) სახელს.
- ოპერანდები გამოიყოფა მძიმეებით.
- **კონსტანტები:** ათობითი ან თექვსმეტობითი (`0x`), რომლებიც 32 ბიტში უნდა ეტეოდეს (`-2147483648`-დან `0xFFFFFFFF`-მდე).

### დირექტივები

- `.string label "text"` — null-terminated string (label-ის შემდეგ მძიმე არასავალდებულოა).
- `.word label val1 [val2 ...]` — word ტიპის მონაცემი ლეიბლთან.

სტრიქონში მუშაობს `\n`, `\t`, `\r`, `\0`, `\\` და `\"`; სტრიქონის შიგნით `#` და `;` კომენტარად არ ითვლება. ტექსტი ინახება UTF-8 კოდირებით.

## ჩაშენებული ფუნქციები (a-register კონვენცია)

არგუმენტები და დასაბრუნებელი მნიშვნელობები იყენებენ **a0**, **a1**, **a2**, ... რეგისტრებს:

| ფუნქცია | input | output |
|---------|--------|--------|
| **printf** | a0 = ფორმატის სტრიქონის მისამართი; a1, a2, ... = მნიშვნელობები `%d`, `%x`, `%c`, `%s`-ისთვის (`%%` ბეჭდავს `%`-ს) | ბეჭდავს ტექსტს; a0 = დაბეჭდილი ბაიტების რაოდენობა |
| **strlen** | a0 = სტრიქონის მისამართი | a0 = სიგრძე (ბაიტებში) |
| **malloc** | a0 = ზომა (ბაიტებში) | a0 = პოინტერი (ან 0 შეცდომისას) |
| **free** | a0 = malloc-ის პოინტერი (0 იგნორირდება) | — |
| **realloc** | a0 = ptr, a1 = new_size | a0 = ახალი პოინტერი (ან 0) |

`CALL printf` (და სხვა ჩაშენებული სახელები) ამოიცნობა და სრულდება ადგილზე (სტეკზე მონაცემების დამატების გარეშე).

ჩაშენებული ფუნქციები ცვლიან მხოლოდ **a0**-ს. მათი გამოძახება პოინტერითაც შეიძლება (`LA a1, strlen`, შემდეგ `CALL a1`). არასწორი პოინტერის `free` / `realloc` (მათ შორის ორმაგი `free`) იწვევს **MemoryAccessError**-ს.

## გაშვება

საჭიროა Python 3.10 ან უფრო ახალი ვერსია; დამატებით არაფრის დაყენება არ არის საჭირო.

```bash
# პროგრამის გაშვება
python3 -m emulator.cli examples/hello.asm

# Trace რეჟიმში (ყოველი ნაბიჯის შემდეგ: PC + ინსტრუქცია + რეგისტრების მდგომარეობა)
python3 -m emulator.cli examples/sum_loop.asm --trace

# ნაბიჯების ლიმიტის შეცვლა (ნაგულისხმევად 1000000)
python3 -m emulator.cli examples/gcd.asm --max-steps 5000000
```

### მაგალითები

გაუშვით **hello.asm** :

```bash
python3 -m emulator.cli examples/hello.asm
```

გაუშვით **hello_strlen.asm** :

```bash
python3 -m emulator.cli examples/hello_strlen.asm --trace
```

გაუშვით **sum_loop.asm** :

```bash
python3 -m emulator.cli examples/sum_loop.asm --trace
```

გაუშვით **sum_1_to_n.asm** :

```bash
python3 -m emulator.cli examples/sum_1_to_n.asm --trace
```

გაუშვით **gcd.asm** (ევკლიდეს ალგორითმი — gcd(1071, 462)):

```bash
python3 -m emulator.cli examples/gcd.asm --trace
```

გაუშვით **fact_iter_stack.asm**:

```bash
python3 -m emulator.cli examples/fact_iter_stack.asm --trace
```

გაუშვით **call_register.asm** (ფუნქციის გამოძახება რეგისტრით):

```bash
python3 -m emulator.cli examples/call_register.asm
```

გაუშვით **div_truncation.asm** (DIV ნულისკენ დამრგვალებით, -3/2 = -1):

```bash
python3 -m emulator.cli examples/div_truncation.asm
```

გაუშვით **heap_array.asm** :

```bash
python3 -m emulator.cli examples/heap_array.asm --trace
```

გაუშვით **invalid_mem_access.asm** (არასწორი მეხსიერების წვდომა):

```bash
python3 -m emulator.cli examples/invalid_mem_access.asm
```

## ტესტების გაშვება

ყველა ტესტის გაშვება :

```bash
python3 -m unittest discover -s tests -v
```

## შეცდომებზე მუშაობა

- **ParseError:** უცნობი ინსტრუქცია, ოპერანდების არასწორი რაოდენობა ან ტიპი, 32 ბიტში ვერ ჩატეული კონსტანტა, განუსაზღვრელი ან გამეორებული ლეიბლი. შეტყობინებაში მითითებულია ხაზის ნომერი.
- **MemoryAccessError:** მეხსიერების არასწორი გამოყენება ან მისამართი.
- **ExecutionError:** ნულზე გაყოფა, სტეკის გადავსება, არასწორი PC, ნაბიჯების ლიმიტის გადაჭარბება.
