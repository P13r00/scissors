SECTIONS { . = 0x1000; .text : { *(.text*) *(.audio*) } .rodata : { *(.rodata*) }
 . = 0x20000000; .data : { *(.data*) } .bss : { *(.bss*) *(COMMON) } /DISCARD/ : { *(.ARM.*) *(.comment) } }
