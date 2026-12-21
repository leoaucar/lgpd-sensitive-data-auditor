"""Cases for the detectors. The Python and the SQL versions must agree on every one.

The CPFs use the demo's offset, so none is officially valid. Phones use area code 23, which was
never assigned.
"""

from auditor.core.br_numbers import cpf_check_digits

DEMO = 1
CPF = "123456780" + cpf_check_digits("123456780", DEMO)
DOTTED = f"{CPF[:3]}.{CPF[3:6]}.{CPF[6:9]}-{CPF[9:]}"
WRONG = CPF[:10] + str((int(CPF[10]) + 1) % 10)

NOT_CPFS = [
    WRONG,
    "11111111111",
    "111.111.111-11",
    CPF[:10],
    f"{CPF}0",
    f"{CPF}\n",
    f" {CPF}",
    "",
    "***",
    DOTTED.replace("-", "."),
    DOTTED.replace(".", ""),
    f"CPF {CPF}",
]

# Each text, with how many numbers look like a CPF and how many are valid.
CPF_TEXTS = {
    f"CPF {CPF} confirmado": (1, 1),
    f"CPF: {DOTTED}.": (1, 1),
    f"{CPF},{DOTTED}": (2, 2),
    f"protocolo {WRONG}, CPF {CPF}": (2, 1),
    "ligar para 11111111111": (1, 0),
    # A letter or digit touching the number means it is part of something longer.
    f"a{CPF}": (0, 0),
    f"{CPF}é": (0, 0),
    f"9{CPF}": (0, 0),
    f"{DOTTED}7": (0, 0),
    "sem números": (0, 0),
    "": (0, 0),
}

PHONES = [
    "(23) 91234-5678",
    "(23)91234-5678",
    "(23) 912345678",
    "(23) 91234 5678",
    "23 91234-5678",
    "+55 (23) 91234-5678",
    "91234-5678",
    "(23) 2234-5678",
    "(23) 22345678",
    "23 2234-5678",
]
PHONE_TEXTS = [f"Ligar para {phone}, à tarde." for phone in PHONES]

NOT_PHONES = [
    "23912345678",
    CPF,
    DOTTED,
    "2026-12-21",
    "biênio 2025-2026",
    "CEP 00123-456",
    "x91234-5678",
    "91234-56789",
    "(23) 11234-5678",
    "",
]
