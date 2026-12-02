proc criba {n} {
    if {$n < 2} {
        return [list]
    }

    # Marcar como candidatos los numeros de 2 a n.
    set marca [list 0 0]
    for {set i 2} {$i <= $n} {incr i} {
        lappend marca 1
    }

    # Tachar los multiplos de cada primo encontrado.
    for {set p 2} {$p * $p <= $n} {incr p} {
        set candidato [lindex $marca $p]
        if {$candidato == 1} {
            set inicio [expr {$p * $p}]
            for {set m $inicio} {$m <= $n} {incr m $p} {
                lset marca $m 0
            }
        }
    }

    # Recoger los numeros que conservaron la marca 1.
    set primos [list]
    for {set i 2} {$i <= $n} {incr i} {
        set candidato [lindex $marca $i]
        if {$candidato == 1} {
            lappend primos $i
        }
    }

    return $primos
}

puts [criba 30]
