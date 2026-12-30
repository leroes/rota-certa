import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

SCHEMA_VERSION = "2.0.0"

PERFIS_ATIVOS = {"PEDESTRE", "A", "B"}
PERFIS_RESERVADOS = {"CICLISTA", "ACC", "C", "D", "E"}
PERFIS_VALIDOS = PERFIS_ATIVOS | PERFIS_RESERVADOS
STATUS_PERFIL_VALIDOS = {"ativo", "em_breve"}
PERSPECTIVAS_VALIDAS = {"pedestre", "condutor", "ambos"}

MODULOS_VALIDOS = {
    "sinalizacao",
    "legislacao",
    "direcao_defensiva",
    "primeiros_socorros",
    "mecanica_meio_ambiente",
    "desvio_moto",
    "pedestre_cidadania",
}
ZONAS_VALIDAS = {
    "bairro",
    "centro",
    "rodovia",
    "desvio_moto",
    "desvio_pedestre",
}
ZONAS_RESERVADAS = {
    "desvio_ciclovia",
    "rota_cargas",
    "rota_coletivo",
}
TIPOS_VALIDOS = {
    "multipla_escolha",
    "verdadeiro_falso",
    "combinar_pares",
    "montar_regra",
}
CAMPOS_OBRIGATORIOS = {
    "id",
    "modulo",
    "perfis",
    "perspectiva",
    "zona_mapa",
    "tipo",
    "dificuldade",
    "enunciado",
    "resposta_correta",
    "dica_socratica",
    "explicacao",
    "ctb_ref",
    "tags",
    "revisado",
}
ASSETS_PROTOTIPO = {
    "svg_placa": {
        "R-1", "R-2", "R-4a", "R-4b", "R-6a", "R-6b", "R-6c", "R-7", "R-19", "R-29",
        "A-2a", "A-14", "A-18", "A-28", "A-32a", "A-32b", "A-33a",
    },
    "svg_diagrama": {
        "rotatoria",
        "regra_direita",
        "linha_amarela_dupla",
        "linha_amarela_mista",
        "linha_branca",
        "semaforo_amarelo",
        "travessia_pedestre",
    },
}
PERFIS_CONFIG_PADRAO = [
    {
        "id": "PEDESTRE",
        "nome": "Pedestre",
        "status": "ativo",
        "avatar": "pedestre",
        "zona_mapa": "desvio_pedestre",
        "hud_metrica": "Alertas",
        "hud_limite": 4,
    },
    {
        "id": "A",
        "nome": "CNH A (Moto)",
        "status": "ativo",
        "avatar": "moto",
        "zona_mapa": "desvio_moto",
        "hud_metrica": "Pontos CNH",
        "hud_limite": 20,
    },
    {
        "id": "B",
        "nome": "CNH B (Carro)",
        "status": "ativo",
        "avatar": "carro",
        "zona_mapa": "centro",
        "hud_metrica": "Pontos CNH",
        "hud_limite": 20,
    },
    {
        "id": "CICLISTA",
        "nome": "Ciclista",
        "status": "em_breve",
        "avatar": "bike",
        "zona_mapa": "desvio_ciclovia",
    },
    {
        "id": "ACC",
        "nome": "ACC (Ciclomotores)",
        "status": "em_breve",
        "avatar": "moto",
        "zona_mapa": "desvio_moto",
    },
    {
        "id": "C",
        "nome": "CNH C (Cargas)",
        "status": "em_breve",
        "avatar": "caminhao",
        "zona_mapa": "rota_cargas",
    },
    {
        "id": "D",
        "nome": "CNH D (Coletivo)",
        "status": "em_breve",
        "avatar": "onibus",
        "zona_mapa": "rota_coletivo",
    },
    {
        "id": "E",
        "nome": "CNH E (Articulados)",
        "status": "em_breve",
        "avatar": "carreta",
        "zona_mapa": "rota_cargas",
    },
]

ID_REGEX = re.compile(r"^[A-Z]{2,6}-\d{3,}$")
PALAVRAS_CANDIDATAS_PEDESTRE = {
    "pedestre", "pedestres", "faixa", "semaforo", "travessia", "calcada",
    "escola", "escolar", "samu", "192", "193", "emergencia",
}


def carregar_json(caminho: Path) -> dict:
    with caminho.open("r", encoding="utf-8") as f:
        dados = json.load(f)
    if not isinstance(dados, dict) or not isinstance(dados.get("questoes"), list):
        raise ValueError(f"{caminho}: esperado objeto JSON com a lista 'questoes'.")
    return dados


def salvar_json(caminho: Path, dados: dict, minificado: bool = False) -> None:
    with caminho.open("w", encoding="utf-8") as f:
        if minificado:
            json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(dados, f, ensure_ascii=False, indent=2)
            f.write("\n")


def normalizar_texto(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpo = re.sub(r"[^a-z0-9\s]", "", sem_acento.lower())
    return re.sub(r"\s+", " ", limpo).strip()


def validar_perfis_config(config: object) -> list[str]:
    erros: list[str] = []
    if not isinstance(config, list) or not config:
        return ["[perfis_config] deve ser uma lista não vazia de objetos."]
    ids_vistos: set[str] = set()
    zonas_ok = ZONAS_VALIDAS | ZONAS_RESERVADAS
    for idx, item in enumerate(config):
        if not isinstance(item, dict):
            erros.append(f"[perfis_config[{idx}]] deve ser um objeto JSON.")
            continue
        pid = item.get("id")
        if pid not in PERFIS_VALIDOS:
            erros.append(f"[perfis_config[{idx}]] id inválido: {pid}")
        elif pid in ids_vistos:
            erros.append(f"[perfis_config] id duplicado: {pid}")
        else:
            ids_vistos.add(pid)
        if not isinstance(item.get("nome"), str) or not item["nome"].strip():
            erros.append(f"[perfis_config:{pid}] 'nome' vazio ou inválido.")
        if item.get("status") not in STATUS_PERFIL_VALIDOS:
            erros.append(f"[perfis_config:{pid}] 'status' deve ser 'ativo' ou 'em_breve'.")
        if item.get("zona_mapa") not in zonas_ok:
            erros.append(f"[perfis_config:{pid}] zona_mapa desconhecida: {item.get('zona_mapa')}")
    return erros


def validar_questao(q: dict, idx: int) -> tuple[list[str], list[str]]:
    erros: list[str] = []
    avisos: list[str] = []
    ref = q.get("id") or f"item[{idx}]"

    if "categoria_cnh" in q:
        erros.append(
            f"[{ref}] Campo legado 'categoria_cnh' encontrado. "
            "Execute o subcomando 'migrar' para converter para o schema v2."
        )
        return erros, avisos

    faltando = CAMPOS_OBRIGATORIOS - set(q.keys())
    if faltando:
        erros.append(f"[{ref}] Campos obrigatórios ausentes: {sorted(faltando)}")
        return erros, avisos

    if not isinstance(q["id"], str) or not ID_REGEX.match(q["id"]):
        erros.append(f"[{ref}] ID fora do padrão PREFIXO-000 (ex.: PED-001).")

    if q["modulo"] not in MODULOS_VALIDOS:
        erros.append(f"[{ref}] Módulo inválido: {q['modulo']}")

    if q["zona_mapa"] not in ZONAS_VALIDAS:
        if q["zona_mapa"] in ZONAS_RESERVADAS:
            avisos.append(f"[{ref}] zona_mapa '{q['zona_mapa']}' ainda está marcada como futura.")
        else:
            erros.append(f"[{ref}] zona_mapa inválida: {q['zona_mapa']}")

    perfis = q["perfis"]
    if not isinstance(perfis, list) or not perfis or not all(isinstance(p, str) for p in perfis):
        erros.append(f"[{ref}] 'perfis' deve ser uma lista não vazia de strings.")
    elif not set(perfis).issubset(PERFIS_VALIDOS):
        erros.append(f"[{ref}] 'perfis' contém valores inválidos: {perfis}")
    elif len(set(perfis)) != len(perfis):
        erros.append(f"[{ref}] 'perfis' contém valores duplicados: {perfis}")
    else:
        futuros = set(perfis) & PERFIS_RESERVADOS
        if futuros:
            avisos.append(f"[{ref}] usa perfil(is) ainda em breve: {sorted(futuros)}")

    perspectiva = q["perspectiva"]
    if perspectiva not in PERSPECTIVAS_VALIDAS:
        erros.append(f"[{ref}] 'perspectiva' inválida: {perspectiva} (use pedestre, condutor ou ambos).")

    dif = q["dificuldade"]
    if isinstance(dif, bool) or dif not in {1, 2, 3}:
        erros.append(f"[{ref}] dificuldade deve ser 1, 2 ou 3.")

    pts = q.get("pontos_infracao")
    if pts is not None and (isinstance(pts, bool) or not isinstance(pts, int) or pts <= 0):
        erros.append(f"[{ref}] 'pontos_infracao' deve ser inteiro positivo.")

    if not isinstance(q["revisado"], bool):
        erros.append(f"[{ref}] 'revisado' deve ser boolean (true/false).")

    for campo_texto in ("enunciado", "dica_socratica", "explicacao", "ctb_ref"):
        if not isinstance(q[campo_texto], str) or not q[campo_texto].strip():
            erros.append(f"[{ref}] '{campo_texto}' vazio ou inválido.")

    if isinstance(q["dica_socratica"], str) and len(q["dica_socratica"]) > 220:
        avisos.append(f"[{ref}] dica_socratica longa ({len(q['dica_socratica'])} chars); prefira 1-2 frases.")

    if not isinstance(q["tags"], list) or not q["tags"] or not all(isinstance(t, str) and t.strip() for t in q["tags"]):
        erros.append(f"[{ref}] 'tags' deve ser uma lista não vazia de strings.")

    asset = q.get("asset")
    if asset is not None:
        if not isinstance(asset, dict) or asset.get("tipo") not in ASSETS_PROTOTIPO or not isinstance(asset.get("id"), str):
            erros.append(f"[{ref}] 'asset' inválido: {asset}")
        elif asset["id"] not in ASSETS_PROTOTIPO[asset["tipo"]]:
            avisos.append(f"[{ref}] asset '{asset['id']}' ainda não existe nos SVGs do app.")

    tipo = q["tipo"]
    resp = q["resposta_correta"]

    if tipo == "multipla_escolha":
        alts = q.get("alternativas")
        if not isinstance(alts, list) or len(alts) < 2:
            erros.append(f"[{ref}] 'alternativas' exige ao menos 2 itens.")
        else:
            ids_alt = [a.get("id") for a in alts if isinstance(a, dict)]
            textos_validos = all(isinstance(a, dict) and isinstance(a.get("texto"), str) and a["texto"].strip() for a in alts)
            if len(ids_alt) != len(alts) or len(set(ids_alt)) != len(ids_alt) or not textos_validos:
                erros.append(f"[{ref}] 'alternativas' com IDs duplicados ou textos vazios.")
            elif resp not in ids_alt:
                erros.append(f"[{ref}] resposta_correta '{resp}' não existe em alternativas ({ids_alt}).")

    elif tipo == "verdadeiro_falso":
        if not isinstance(resp, bool):
            erros.append(f"[{ref}] resposta_correta em verdadeiro_falso deve ser true/false.")

    elif tipo == "combinar_pares":
        if not isinstance(resp, list) or len(resp) < 2:
            erros.append(f"[{ref}] combinar_pares exige ao menos 2 pares.")
        else:
            termos = [p.get("termo") for p in resp if isinstance(p, dict)]
            ok = all(
                isinstance(p, dict)
                and isinstance(p.get("termo"), str) and p["termo"].strip()
                and isinstance(p.get("definicao"), str) and p["definicao"].strip()
                for p in resp
            )
            if not ok or len(set(termos)) != len(termos):
                erros.append(f"[{ref}] pares inválidos ou termos duplicados em combinar_pares.")

    elif tipo == "montar_regra":
        if not isinstance(resp, dict):
            erros.append(f"[{ref}] montar_regra exige objeto com 'sequencia_correta' e 'distratores'.")
        else:
            seq = resp.get("sequencia_correta")
            dist = resp.get("distratores", [])
            if not isinstance(seq, list) or len(seq) < 2 or not all(isinstance(x, str) and x.strip() for x in seq):
                erros.append(f"[{ref}] 'sequencia_correta' exige ao menos 2 trechos de texto.")
            if not isinstance(dist, list) or not all(isinstance(x, str) and x.strip() for x in dist):
                erros.append(f"[{ref}] 'distratores' deve ser uma lista de strings.")

    else:
        erros.append(f"[{ref}] Tipo desconhecido: {tipo}")

    return erros, avisos


def validar_banco(dados: dict, limiar_dup: float = 0.85) -> tuple[list[str], list[str]]:
    questoes = dados["questoes"]
    erros: list[str] = []
    avisos: list[str] = []
    ids_vistos: set[str] = set()

    if "perfis_config" in dados:
        erros.extend(validar_perfis_config(dados["perfis_config"]))

    for idx, q in enumerate(questoes):
        if not isinstance(q, dict):
            erros.append(f"[item[{idx}]] Questão deve ser um objeto JSON.")
            continue
        qid = q.get("id")
        if isinstance(qid, str):
            if qid in ids_vistos:
                erros.append(f"[{qid}] ID duplicado no banco.")
            ids_vistos.add(qid)
        e, a = validar_questao(q, idx)
        erros.extend(e)
        avisos.extend(a)

    textos = [
        (q.get("id", f"item[{i}]"), normalizar_texto(q.get("enunciado", "")))
        for i, q in enumerate(questoes)
        if isinstance(q, dict) and isinstance(q.get("enunciado"), str)
    ]
    for i in range(len(textos)):
        id_a, txt_a = textos[i]
        if not txt_a:
            continue
        for j in range(i + 1, len(textos)):
            id_b, txt_b = textos[j]
            if not txt_b:
                continue
            sim = SequenceMatcher(None, txt_a, txt_b).ratio()
            if sim >= limiar_dup:
                avisos.append(f"[{id_a} vs {id_b}] Enunciados muito parecidos ({sim:.0%}).")

    return erros, avisos


def imprimir_resumo(dados: dict) -> None:
    questoes = [q for q in dados["questoes"] if isinstance(q, dict)]
    total = len(questoes)
    revisadas = sum(1 for q in questoes if q.get("revisado") is True)
    por_modulo = Counter(q.get("modulo") for q in questoes)
    por_tipo = Counter(q.get("tipo") for q in questoes)
    por_perspectiva = Counter(q.get("perspectiva") for q in questoes)
    por_perfil = Counter(p for q in questoes for p in (q.get("perfis") or []))

    print(f"\nSchema: {dados.get('schema_version', '?')} | Total: {total} questões | Revisadas no CTB: {revisadas}/{total}")
    print("Por módulo:      ", dict(por_modulo))
    print("Por tipo:        ", dict(por_tipo))
    print("Por perfil:      ", dict(por_perfil))
    print("Por perspectiva: ", dict(por_perspectiva))


def inferir_perspectiva(q: dict) -> str:
    perfis = set(q.get("perfis") or [])
    tem_ped = "PEDESTRE" in perfis
    tem_cond = bool(perfis & {"A", "B", "ACC", "C", "D", "E", "CICLISTA"})
    if tem_ped and tem_cond:
        return "ambos"
    if tem_ped or q.get("modulo") == "pedestre_cidadania":
        return "pedestre"
    return "condutor"


def cmd_migrar(args: argparse.Namespace) -> None:
    origem = Path(args.entrada)
    destino = origem if args.in_place else Path(args.saida)
    if not args.in_place and not args.saida:
        print("ERRO: informe o arquivo de saída ou use --in-place.")
        sys.exit(1)

    dados = carregar_json(origem)
    migradas: list[dict] = []
    candidatas_pedestre: list[str] = []
    convertidas = 0

    for q in dados["questoes"]:
        item = dict(q)
        if "categoria_cnh" in item:
            antigas = item.pop("categoria_cnh")
            if "perfis" not in item:
                # Preserva ordem removendo eventuais duplicatas
                item["perfis"] = list(dict.fromkeys(antigas)) if isinstance(antigas, list) else antigas
            convertidas += 1

        if "perspectiva" not in item:
            item["perspectiva"] = inferir_perspectiva(item)

        if "PEDESTRE" not in (item.get("perfis") or []):
            tokens = set(normalizar_texto(item.get("enunciado", "")).split())
            tags = {normalizar_texto(t) for t in (item.get("tags") or []) if isinstance(t, str)}
            if item.get("modulo") in {"sinalizacao", "legislacao", "primeiros_socorros"} and (
                (tokens | tags) & PALAVRAS_CANDIDATAS_PEDESTRE
            ):
                candidatas_pedestre.append(item.get("id", "?"))

        migradas.append(item)

    novo_banco = {
        "schema_version": SCHEMA_VERSION,
        "atualizado_em": date.today().isoformat(),
        "perfis_config": dados.get("perfis_config") or PERFIS_CONFIG_PADRAO,
        "questoes": migradas,
    }

    erros, avisos = validar_banco(novo_banco)
    for av in avisos:
        print(f"AVISO: {av}")
    if erros:
        for er in erros:
            print(f"ERRO:  {er}")
        sys.exit(1)

    salvar_json(destino, novo_banco, minificado=False)
    print(f"Migração concluída: {convertidas} questão(ões) convertida(s) -> {destino}")
    if candidatas_pedestre:
        print(
            "Dica de curadoria — avalie se estas questões também servem para 'PEDESTRE' (com perspectiva 'ambos'): "
            + ", ".join(candidatas_pedestre)
        )
    imprimir_resumo(novo_banco)


def cmd_validar(args: argparse.Namespace) -> None:
    dados = carregar_json(Path(args.arquivo))
    erros, avisos = validar_banco(dados, args.limiar)

    for av in avisos:
        print(f"AVISO: {av}")
    for er in erros:
        print(f"ERRO:  {er}")

    imprimir_resumo(dados)
    if erros:
        sys.exit(1)
    print("\nOK: banco v2 válido.")


def cmd_mesclar(args: argparse.Namespace) -> None:
    caminho_base = Path(args.base)
    base = carregar_json(caminho_base)
    novas = carregar_json(Path(args.novas))

    erros_base, _ = validar_banco(base)
    if erros_base:
        for er in erros_base:
            print(f"ERRO (base): {er}")
        sys.exit(1)

    erros_novas, avisos = validar_banco(novas)
    for av in avisos:
        print(f"AVISO (lote): {av}")
    if erros_novas:
        for er in erros_novas:
            print(f"ERRO (lote): {er}")
        sys.exit(1)

    ids_existentes = {q["id"] for q in base["questoes"]}
    adicionadas = 0
    ignoradas = 0

    for q in novas["questoes"]:
        if q["id"] in ids_existentes:
            ignoradas += 1
            print(f"IGNORADA (ID já existe): {q['id']}")
            continue
        base["questoes"].append(q)
        ids_existentes.add(q["id"])
        adicionadas += 1

    base["schema_version"] = SCHEMA_VERSION
    base["atualizado_em"] = date.today().isoformat()
    base.setdefault("perfis_config", PERFIS_CONFIG_PADRAO)

    salvar_json(caminho_base, base, minificado=False)
    print(f"\nMesclagem concluída: +{adicionadas} novas | {ignoradas} ignoradas.")
    imprimir_resumo(base)


def cmd_exportar(args: argparse.Namespace) -> None:
    base = carregar_json(Path(args.base))
    erros, _ = validar_banco(base)
    if erros:
        for er in erros:
            print(f"ERRO: {er}")
        sys.exit(1)

    selecionadas = [
        q for q in base["questoes"]
        if args.incluir_pendentes or q.get("revisado") is True
    ]
    pacote = {
        "schema_version": SCHEMA_VERSION,
        "atualizado_em": base.get("atualizado_em", date.today().isoformat()),
        "perfis_config": base.get("perfis_config") or PERFIS_CONFIG_PADRAO,
        "total": len(selecionadas),
        "questoes": selecionadas,
    }
    saida = Path(args.saida)
    salvar_json(saida, pacote, minificado=True)
    print(f"Exportado {len(selecionadas)} questões (schema {SCHEMA_VERSION}) para {saida}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerenciador e validador v2 do banco do Rota Certa.")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_mig = sub.add_parser("migrar", help="Converte lote/banco v1 (categoria_cnh) para v2 (perfis + perspectiva).")
    p_mig.add_argument("entrada")
    p_mig.add_argument("saida", nargs="?", help="Arquivo de saída v2.")
    p_mig.add_argument("--in-place", action="store_true", help="Sobrescreve o arquivo de entrada.")
    p_mig.set_defaults(func=cmd_migrar)

    p_val = sub.add_parser("validar", help="Valida schema v2, perfis_config, gabaritos e duplicidades.")
    p_val.add_argument("arquivo")
    p_val.add_argument("--limiar", type=float, default=0.85, help="Similaridade (0-1) para alerta de duplicata.")
    p_val.set_defaults(func=cmd_validar)

    p_mes = sub.add_parser("mesclar", help="Valida um lote v2 novo e mescla no banco principal.")
    p_mes.add_argument("base")
    p_mes.add_argument("novas")
    p_mes.set_defaults(func=cmd_mesclar)

    p_exp = sub.add_parser("exportar", help="Gera banco_prod.json minificado só com questões revisadas.")
    p_exp.add_argument("base")
    p_exp.add_argument("saida")
    p_exp.add_argument("--incluir-pendentes", action="store_true")
    p_exp.set_defaults(func=cmd_exportar)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()