# Demo de la exposición: un poco de todo el lenguaje
set nombre "Compiladores"
puts "Hola, $nombre"

# Interpolación con sustitución de comando dentro de comillas
set x 4
puts "doble=[expr {$x * 2}]"

# Decisiones con elseif
proc clasificar {n} {
    if {$n < 0} {
        return negativo
    } elseif {$n == 0} {
        return cero
    } else {
        return positivo
    }
}
foreach v {-3 0 7} {
    puts "$v es [clasificar $v]"
}

# Ciclo while con break
set i 0
while {1} {
    incr i
    if {$i > 3} {break}
    puts "vuelta $i"
}

# Fibonacci recursivo
proc fib {n} {
    if {$n < 2} {return $n}
    return [expr {[fib [expr {$n - 1}]] + [fib [expr {$n - 2}]]}]
}
puts "fib(10) = [fib 10]"
