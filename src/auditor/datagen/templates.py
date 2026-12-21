"""Sentences for the free-text notes. All were written for this project.

They hold no names, emails or addresses. The only numbers in the finished notes come from the
generator, through {cpf}, {phone} and {protocolo}.
"""

PLAIN = [
    "Família orientada sobre a atualização do cadastro.",
    "Atendimento de rotina, sem pendências.",
    "Solicitou informações sobre os documentos necessários.",
    "Encaminhamento feito para a rede de saúde.",
    "Pessoa relatou dificuldade para comparecer no horário marcado.",
    "Visita remarcada a pedido da família.",
    "Orientações sobre matrícula escolar repassadas.",
    "Relatou mudança recente na renda da família.",
    "Participou da reunião do grupo de convivência.",
    "Acompanhamento mensal realizado conforme combinado.",
    "Dúvidas sobre o benefício foram esclarecidas.",
    "Aguardando retorno da equipe técnica.",
]

# P3: identifiers typed into the notes, as happens when a form has no proper field for them.
WITH_CPF = [
    "Cadastro conferido, CPF {cpf} confirmado no atendimento.",
    "Pediu segunda via do comprovante. CPF: {cpf}.",
    "Divergência no sistema para o CPF {cpf}, verificar.",
]
WITH_PHONE = [
    "Prefere contato pelo telefone {phone} no período da tarde.",
    "Novo telefone informado: {phone}.",
    "Ligar para {phone} antes da próxima visita.",
]
WITH_BOTH = [
    "CPF {cpf} conferido, retornar no telefone {phone}.",
    "Atualizar cadastro: CPF {cpf}, telefone {phone}.",
]

# Harmless 11-digit numbers, so that the CPF detector has something to confuse.
WITH_PROTOCOL = [
    "Solicitação registrada com o protocolo {protocolo}.",
    "Protocolo {protocolo} em análise pela equipe.",
    "Consultar andamento pelo protocolo {protocolo}.",
]
