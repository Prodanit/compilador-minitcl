# Error de ejecución: el programa empieza bien y falla dentro de un procedimiento
proc promedio {lista} {
    set suma 0
    foreach n $lista {
        set suma [expr {$suma + $n}]
    }
    return [expr {$suma / [llength $lista]}]
}
puts "Promedio 1: [promedio {2 4 6}]"
puts "Promedio 2: [promedio {}]"
