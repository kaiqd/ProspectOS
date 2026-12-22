"""Cadastra por lote na tela de permissões do WhatsApp do OpenBot no macOS."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from time import monotonic, sleep


ORCA = "/Applications/Orca.app/Contents/Resources/bin/orca"
OPENBOT = "app.openbot.desktop"
NOVO_CONTATO = ("Adicionar contato", "Add contact")
SALVAR = ("Adicionar", "Add")
TELEFONE = ("Número de telefone", "Phone number")
NOME = ("Nome", "Name")
LINHA = re.compile(r"^\s*(\d+)[.:)]?\s+(.+)$")
CAMPO = re.compile(r"text field|text input|edit text|textbox|textfield|campo de texto|AXTextField", re.I)
# O campo do número é um <input type="tel">: o macOS descreve o papel dele como
# "telefone" (ou "telephone"/"phone"), não como campo de texto. Ancorado no
# início da linha pra não pegar os textos de rótulo que citam "telefone".
CAMPO_TELEFONE = re.compile(r"^(?:telefone|telephone|phone)(?:\s|$)", re.I)


def ler_lote(arquivo):
    lote = json.loads(arquivo.read_text(encoding="utf-8"))
    final = lote["final_do_numero_vinculado"]
    contatos = lote["contatos"]
    numeros = set()
    if not re.fullmatch(r"\d{4}", final) or not contatos:
        raise ValueError("Informe o final de quatro dígitos do número vinculado e os contatos.")
    for contato in contatos:
        nome, numero = contato["nome"], contato["telefone"]
        if not nome.strip() or not re.fullmatch(r"\+[1-9]\d{7,14}", numero):
            raise ValueError(f"Nome ou telefone internacional inválido em {contato!r}.")
        if numero in numeros:
            raise ValueError(f"Telefone repetido no lote: {numero}.")
        numeros.add(numero)
    return final, contatos


def chamar_orca(acao, *argumentos, texto=None):
    # Sem --window-id: com ele o Orca às vezes não casa a janela do Electron
    # (window_not_found), mesmo com ela na frente. Sem seletor ele usa a janela
    # principal do OpenBot, e arvore() confere qual janela foi lida.
    comando = [ORCA, "computer", acao, "--app", OPENBOT, "--json"]
    if acao != "list-windows":
        comando.append("--no-screenshot")
    resposta = subprocess.run(
        [*comando, *argumentos], input=texto, text=True, capture_output=True, timeout=20
    )
    try:
        corpo = json.loads(resposta.stdout)
    except json.JSONDecodeError as erro:
        raise RuntimeError(resposta.stderr.strip() or "Orca não devolveu JSON.") from erro
    if not corpo["ok"]:
        detalhe = corpo["error"]
        raise RuntimeError(f'{detalhe["code"]}: {detalhe["message"]}')
    return corpo["result"]


def arvore():
    snapshot = chamar_orca("get-app-state")["snapshot"]
    janela = snapshot.get("window") or {}
    if janela.get("title") != "OpenBot" or janela.get("isMinimized"):
        raise RuntimeError("A janela do OpenBot não está visível.")
    return snapshot["treeText"]


def elementos(texto):
    return [(int(m[1]), m[2]) for linha in texto.splitlines() if (m := LINHA.match(linha))]


def botao(texto, rotulos):
    nomes = "|".join(map(re.escape, rotulos))
    padrao = re.compile(rf'\b(?:(?:AX)?button|botão)\b[\s,:=-]*["“]?(?:{nomes})(?=$|["”]|,|\s+\()', re.I)
    candidatos = [indice for indice, linha in elementos(texto) if padrao.search(linha)]
    if len(candidatos) != 1:
        raise RuntimeError(f"Esperava um botão «{rotulos[0]}», encontrei {len(candidatos)}.")
    return candidatos[0]


def validar_tela(texto, final):
    # Com a acessibilidade do Electron ligada, o mesmo título aparece no bloco e
    # no cabeçalho. Vale o número da lista: um só, e terminado no final esperado.
    titulos = {
        m.strip()
        for m in re.findall(r"(?:Quem pode escrever para|Who can write to)([^\r\n,]*)", texto, re.I)
    }
    if len(titulos) != 1 or not re.search(rf"(?<!\d){final}(?!\d)", next(iter(titulos))):
        raise RuntimeError(f"Abra a lista «Quem pode escrever» do número terminado em {final}.")
    botao(texto, NOVO_CONTATO)


def variantes_do_numero(numero):
    """Dígitos aceitos como o mesmo número. Celular brasileiro (+55, DDD, 9 e mais
    8 dígitos) muitas vezes fica salvo no WhatsApp sem o 9 depois do DDD, e o
    OpenBot grava essa forma: +5585912345678 aparece como +558512345678."""
    digitos = numero[1:]
    variantes = {digitos}
    if digitos.startswith("55") and len(digitos) == 13 and digitos[4] == "9":
        variantes.add(digitos[:4] + digitos[5:])
    return variantes


def telefone_visivel(texto, numero):
    aceitos = variantes_do_numero(numero)
    return any(
        re.sub(r"\D", "", trecho) in aceitos
        for trecho in re.findall(r"\+?[0-9](?:[0-9 ()-]{6,})[0-9]", texto)
    )


def campo(texto, rotulos, posicao):
    campos = [
        (indice, linha) for indice, linha in elementos(texto)
        if CAMPO.search(linha) or CAMPO_TELEFONE.match(linha)
    ]
    rotulados = [item for item in campos if any(rotulo.casefold() in item[1].casefold() for rotulo in rotulos)]
    if len(rotulados) == 1:
        return rotulados[0]
    if len(campos) == 2:
        return campos[posicao]
    raise RuntimeError(f"Não consegui identificar o campo «{rotulos[0]}» com segurança.")


def preencher(rotulos, posicao, valor):
    indice, _ = campo(arvore(), rotulos, posicao)
    chamar_orca("set-value", "--element-index", str(indice), "--value-stdin", texto=valor)
    _, linha = campo(arvore(), rotulos, posicao)
    if valor not in linha:
        raise RuntimeError(f"O valor do campo «{rotulos[0]}» não apareceu na leitura da tela.")


def trazer_janela():
    """Traz o OpenBot pra frente: com o terminal na frente ele pode sumir pro
    Orca. list-windows às vezes devolve zero janelas mesmo com ela aberta, então
    só recusa quando há mais de uma."""
    chamar_orca("get-app-state", "--restore-window")
    if len(chamar_orca("list-windows")["windows"]) > 1:
        raise RuntimeError("Deixe uma única janela do OpenBot aberta na lista de contatos do WhatsApp.")


def cadastrar_com_janela_na_frente(final, contato):
    trazer_janela()
    try:
        return cadastrar(final, contato)
    except RuntimeError as erro:
        if not any(sinal in str(erro) for sinal in ("window_not_found", "não está visível")):
            raise
    # Uma nova tentativa é segura: cadastrar() fecha um formulário que tenha
    # ficado aberto e pula o contato se ele já estiver na lista.
    sleep(1)
    trazer_janela()
    return cadastrar(final, contato)


def cadastrar(final, contato):
    nome, numero = contato["nome"], contato["telefone"]
    tela = arvore()
    if formulario_aberto(tela):
        chamar_orca("click", "--element-index", str(botao(tela, ("Cancelar", "Cancel"))))
        sleep(0.5)
        tela = arvore()
    validar_tela(tela, final)
    if telefone_visivel(tela, numero):
        return Resultado("já aparece na lista")
    chamar_orca("click", "--element-index", str(botao(tela, NOVO_CONTATO)))
    tela = arvore()
    if not any(titulo in tela for titulo in ("Adicionar um contato", "Add a contact")):
        raise RuntimeError("O formulário de contato não apareceu.")
    preencher(TELEFONE, 0, numero)
    preencher(NOME, 1, nome)
    tela = arvore()
    if numero not in campo(tela, TELEFONE, 0)[1] or nome not in campo(tela, NOME, 1)[1]:
        raise RuntimeError("Os dados do formulário não foram confirmados.")
    antes = textos_da_tela(tela)
    chamar_orca("click", "--element-index", str(botao(tela, SALVAR)))

    # Avisos do OpenBot (ex.: número sem WhatsApp) somem em poucos segundos:
    # guarda todo texto novo que aparecer enquanto espera o contato entrar.
    avisos = []
    limite = monotonic() + 15
    while monotonic() < limite:
        tela = arvore()
        for texto in textos_da_tela(tela) - antes:
            if texto not in avisos and nome not in texto and not telefone_visivel(texto, numero):
                avisos.append(texto)
        if not formulario_aberto(tela) and telefone_visivel(tela, numero):
            validar_tela(tela, final)
            return Resultado("cadastrado e confirmado na tela")
        sleep(0.5)

    if formulario_aberto(tela):
        chamar_orca("click", "--element-index", str(botao(tela, ("Cancelar", "Cancel"))))
    motivo = " / ".join(avisos[:3]) or "o OpenBot não mostrou motivo"
    return Resultado(f"não entrou na lista ({motivo})", recusado=True)


class Resultado(str):
    def __new__(cls, texto, recusado=False):
        objeto = super().__new__(cls, texto)
        objeto.recusado = recusado
        return objeto


def formulario_aberto(tela):
    return any(titulo in tela for titulo in ("Adicionar um contato", "Add a contact"))


def textos_da_tela(tela):
    """Rótulos e valores da árvore, sem o índice do elemento nem os botões de
    janela, pra comparar o que surgiu na tela depois de um clique."""
    textos = set()
    for linha in tela.splitlines():
        texto = re.sub(r"^\s*\d+\s+", "", linha).strip()
        if texto and not texto.startswith("The focused UI element"):
            textos.add(texto[:200])
    return textos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lote", nargs="?", type=Path, default=Path(__file__).with_name("contatos-whatsapp.json"))
    parser.add_argument("--aplicar", action="store_true", help="Cadastra os números na tela aberta do OpenBot.")
    args = parser.parse_args()
    final, contatos = ler_lote(args.lote)
    if not args.aplicar:
        print(f"Prévia para o número vinculado terminado em {final}.")
        for contato in contatos:
            partes = [contato["nome"], contato["telefone"], contato.get("nota")]
            print(" · ".join(parte for parte in partes if parte))
        return
    recusados, seguidos = [], 0
    for contato in contatos:
        try:
            resultado = cadastrar_com_janela_na_frente(final, contato)
        except RuntimeError as erro:
            raise RuntimeError(f'{contato["nome"]}: {erro}') from erro
        print(f'{contato["nome"]}: {resultado}', flush=True)
        if resultado.recusado:
            recusados.append(contato["nome"])
            seguidos += 1
            # Três recusas seguidas indicam que algo mudou na tela, não no número.
            if seguidos == 3:
                raise RuntimeError("Três contatos seguidos não entraram. Confira a tela do OpenBot antes de continuar.")
        else:
            seguidos = 0
    if recusados:
        raise RuntimeError(f"{len(recusados)} contato(s) não entraram: {', '.join(recusados)}.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as erro:
        raise SystemExit(f"Cadastro interrompido. {erro}") from erro
