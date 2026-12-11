# -*- coding: utf-8 -*-
"""
SOMBRA AI — BOT DISCORD
Python 3.10+ | discord.py 2.x

TERMUX:
pkg update -y && pkg upgrade -y
pkg install python -y
pip install -U discord.py
python bot.py

Configure DISCORD_TOKEN and DISCORD_OWNER_ID as environment variables (Render Environment).
No Discord Developer Portal, habilite MESSAGE CONTENT INTENT e SERVER MEMBERS INTENT.
Todos os comandos são usados mencionando o bot:
@SOMBRA AI economia
@SOMBRA AI diversão
@SOMBRA AI ativar
@SOMBRA AI mines 500
"""

import os
import re
import json
import random
import asyncio
import logging
from datetime import datetime, timezone, timedelta

import discord
from discord.ext import commands
from discord import app_commands

# ================= CONFIGURAÇÃO =================
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
try:
    DISCORD_OWNER_ID = int(os.getenv("DISCORD_OWNER_ID", "0").strip())
except ValueError:
    raise SystemExit("ERRO: DISCORD_OWNER_ID precisa ser um número inteiro.")
BOT_NOME = "SOMBRA AI"

ARQ_ATIVOS = "sombra_servidores_ativos.json"
ARQ_TEMPO = "sombra_tempo.json"
ARQ_AVISOS = "sombra_avisos.json"
ARQ_MANUTENCAO = "sombra_manutencao.json"
ARQ_ESPECTROS = "sombra_espectros.json"
ARQ_ANTILINK = "sombra_antilink.json"
# =================================================

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("SOMBRA")

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned,
    intents=intents,
    help_command=None,
    case_insensitive=True
)

def carregar(arquivo, padrao):
    try:
        with open(arquivo, "r", encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, type(padrao)) else padrao
    except (OSError, json.JSONDecodeError):
        return padrao

def salvar(arquivo, dados):
    temporario = arquivo + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(temporario, arquivo)

ativos = carregar(ARQ_ATIVOS, {})
tempo_global = carregar(ARQ_TEMPO, {"expira": None})
avisos = carregar(ARQ_AVISOS, {})
manutencoes = carregar(ARQ_MANUTENCAO, {})
antilink = carregar(ARQ_ANTILINK, {})
economia = carregar(ARQ_ESPECTROS, {"saldos": {}, "diarios": {}, "trabalho": {}})
for chave in ("saldos", "diarios", "trabalho"):
    economia.setdefault(chave, {})

LIVRES = {"ativar", "desativar", "status", "ping", "botinfo", "time", "economia", "diversao", "moderacao", "membro", "comunidade", "dono", "blacklist", "add", "mensagemglobal", "manutencaoglobal", "reiniciar", "whitelist", "backup", "restaurar"}

def agora():
    return datetime.now(timezone.utc)

def eh_dono_id(user_id):
    return bool(DISCORD_OWNER_ID and user_id == DISCORD_OWNER_ID)

async def eh_dono(ctx):
    return eh_dono_id(ctx.author.id)

def servidor_ativo(guild_id):
    return bool(ativos.get(str(guild_id), False))

def segundos_restantes():
    expira = tempo_global.get("expira")
    if expira is None:
        return None
    return max(0, int(float(expira) - agora().timestamp()))

def tempo_texto(segundos):
    segundos = max(0, int(segundos))
    dias, resto = divmod(segundos, 86400)
    horas, resto = divmod(resto, 3600)
    minutos, segs = divmod(resto, 60)
    partes = []
    if dias: partes.append(f"{dias}d")
    if horas: partes.append(f"{horas}h")
    if minutos: partes.append(f"{minutos}m")
    if segs or not partes: partes.append(f"{segs}s")
    return " ".join(partes)

def converter_tempo(valor):
    valor = valor.lower().replace(" ", "")
    if valor in ("off", "0", "infinito", "ilimitado"):
        return 0
    partes = re.findall(r"(\d+)([smhd])", valor)
    if not partes or "".join(n + u for n, u in partes) != valor:
        raise ValueError("Formato inválido. Exemplos: 30m, 2h, 1d ou 1d2h30m.")
    total = sum(int(n) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[u] for n, u in partes)
    if total < 60 or total > 365 * 86400:
        raise ValueError("O mínimo é 1 minuto e o máximo é 365 dias.")
    return total

def criar_embed(titulo, descricao=None, cor=None):
    e = discord.Embed(title=titulo, description=descricao,
                      color=cor or discord.Color.from_rgb(90, 45, 160), timestamp=agora())
    e.set_footer(text="SOMBRA AI • Sistema de comandos")
    return e

async def responder(ctx, texto=None, *, embed=None):
    await ctx.reply(content=texto, embed=embed, mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none())

async def verificacao_global(ctx):
    if ctx.guild is None:
        if ctx.command and ctx.command.name in {"ping", "botinfo", "time", "economia", "diversao", "moderacao", "membro", "comunidade", "dono"}:
            if ctx.command.name == "time" and not await eh_dono(ctx):
                await responder(ctx, "🔒 Somente o dono do bot pode usar este comando.")
                return False
            return True
        raise commands.NoPrivateMessage()

    nome = ctx.command.name if ctx.command else ""
    if str(ctx.author.id) in blacklist_global and not eh_dono_id(ctx.author.id):
        await responder(ctx, "🚫 Você está na blacklist global e não pode usar os comandos do SOMBRA AI.")
        return False
    if nome in {"ativar", "desativar", "time"}:
        if not await eh_dono(ctx):
            await responder(ctx, "🔒 Somente o dono global do SOMBRA AI pode usar este comando.")
            return False
        return True

    restante = segundos_restantes()
    if restante is not None and restante <= 0:
        await responder(ctx, "⛔ O prazo global terminou. Todos os comandos estão bloqueados. O dono pode renovar com `@SOMBRA AI time 2h`.")
        return False

    if nome in LIVRES:
        return True
    if not servidor_ativo(ctx.guild.id):
        await responder(ctx, "⏸️ SOMBRA AI ainda não foi ativado neste servidor. O dono deve usar `@SOMBRA AI ativar`.")
        return False
    if manutencoes.get(str(ctx.guild.id), False) and not ctx.author.guild_permissions.administrator:
        await responder(ctx, "🛠️ Servidor em manutenção. Apenas administradores podem usar comandos.")
        return False
    return True

bot.add_check(verificacao_global)

async def hierarquia(ctx, membro):
    if membro.id == ctx.author.id:
        await responder(ctx, "Você não pode usar esse comando em si mesmo.")
        return False
    if membro.id == ctx.guild.owner_id:
        await responder(ctx, "Não é possível executar essa ação contra o dono do servidor.")
        return False
    if ctx.author.id != ctx.guild.owner_id and membro.top_role >= ctx.author.top_role:
        await responder(ctx, "Seu cargo precisa estar acima do cargo desse membro.")
        return False
    if ctx.guild.me and membro.top_role >= ctx.guild.me.top_role:
        await responder(ctx, "Meu cargo precisa estar acima do cargo desse membro.")
        return False
    return True

# ================= EVENTOS E CONVERSA =================

@bot.event
async def on_ready():
    if not getattr(bot, "_slash_synced", False):
        try:
            sincronizados = await bot.tree.sync()
            bot._slash_synced = True
            log.info("%s comandos Slash sincronizados", len(sincronizados))
        except discord.HTTPException:
            log.exception("Falha ao sincronizar comandos Slash")
    log.info("%s conectado como %s em %s servidor(es)", BOT_NOME, bot.user, len(bot.guilds))
    try:
        await bot.change_presence(activity=discord.Activity(
            type=discord.ActivityType.watching, name="@SOMBRA AI economia"))
    except discord.HTTPException:
        pass

def limpar_mencao_bot(conteudo):
    if bot.user is None:
        return conteudo.strip()
    return re.sub(rf"<@!?{bot.user.id}>", "", conteudo).strip(" \t\n,.:;!?-")

async def responder_conversa(message, texto):
    normalizado = re.sub(r"\s+", " ", texto.casefold()).strip()
    nome = message.author.display_name
    local = datetime.now(timezone(timedelta(hours=-3)))
    hora, data = local.strftime("%H:%M"), local.strftime("%d/%m/%Y")
    respostas = [
        (r"\b(oi|olá|ola|eae|e aí|opa|salve|fala)\b", f"Oi, {nome}! 😄 Tudo certo? O que você precisa?"),
        (r"\b(bom dia)\b", f"Bom dia, {nome}! ☀️ Agora são {hora}."),
        (r"\b(boa tarde)\b", f"Boa tarde, {nome}! 🌤️ Agora são {hora}."),
        (r"\b(boa noite)\b", f"Boa noite, {nome}! 🌙 Agora são {hora}."),
        (r"\b(que horas são|horas são|horário|horario|hora agora)\b", f"Agora são {hora} (horário de Brasília). ⏰"),
        (r"\b(que dia é hoje|data de hoje|hoje é que dia)\b", f"Hoje é {data}. 📅"),
        (r"\b(tudo bem|como vai|como você está|como vc tá|tá bem)\b", "Estou online e pronto para conversar! 👻 E você?"),
        (r"\b(quem é você|quem e voce|qual seu nome|o que você faz|oq você faz)\b", "Sou o SOMBRA AI! 👻 Tenho comandos de moderação, diversão, comunidade e economia."),
        (r"\b(help|ajuda|comandos|o que sabe fazer|oq sabe fazer)\b", "Use `@SOMBRA AI economia`, `@SOMBRA AI diversão`, `@SOMBRA AI moderação`, `@SOMBRA AI membro` ou `@SOMBRA AI comunidade` para ver os painéis."),
        (r"\b(obrigad[oa]|valeu|vlw|thanks)\b", f"Por nada, {nome}! 💜"),
        (r"\b(tchau|falou|até mais|ate mais|fui)\b", f"Até mais, {nome}! 👋"),
        (r"\b(amor|namoro|apaixonad[oa]|relacionamento)\b", "Relacionamentos precisam de respeito, diálogo e confiança. 💜 Quer contar o que houve?"),
        (r"\b(triste|ansios[oa]|estressad[oa]|sozinh[oa])\b", "Sinto muito. 💜 Se quiser, pode me contar com calma; vou tentar ajudar."),
        (r"\b(piadas?|me faz rir)\b", "Por que o computador foi ao médico? Porque estava com um vírus! 😂"),
        (r"\b(escola|estudar|prova|matemática|matematica|história|historia|ciência|ciencia)\b", "Posso ajudar a estudar e explicar matérias. 📚 Envie a pergunta completa."),
        (r"\b(computador|celular|android|termux|python|programar|código|codigo)\b", "Posso ajudar com tecnologia e programação. 💻 Qual erro ou dúvida apareceu?"),
        (r"\b(discord|servidor|cargo|moderador|staff)\b", "Posso ajudar com cargos, regras, canais e bots do Discord. 🛡️ O que deseja configurar?"),
        (r"\b(jogo|games|minecraft|roblox|free fire|fortnite)\b", "🎮 Qual jogo você está jogando? Posso ajudar com dicas gerais."),
        (r"\b(anime|filme|série|serie|música|musica|livro)\b", "🍿 Me diga o gênero ou o nome da obra e conversamos!"),
        (r"\b(receita|cozinhar|comida|almoço|jantar)\b", "🍽️ Diga quais ingredientes você tem e posso sugerir uma receita."),
        (r"\b(conselho|me ajuda|preciso conversar|posso falar)\b", "Claro. 💜 Pode falar comigo; vou tentar ajudar sem julgar."),
    ]
    resposta = f"Olá, {nome}! 👋 Estou aqui. O que você precisa?" if not normalizado else None
    for padrao, texto_resp in respostas:
        if normalizado and re.search(padrao, normalizado):
            resposta = texto_resp
            break
    if resposta is None:
        resposta = (f"Entendi, {nome}! 🤔 Me dê um pouco mais de contexto para eu tentar ajudar. "
                    "Consigo conversar sobre estudos, tecnologia, Discord, jogos, filmes e assuntos do dia a dia.")
    await message.reply(resposta, mention_author=False, allowed_mentions=discord.AllowedMentions.none())

def mensagem_tem_convite(texto):
    return bool(re.search(r"(discord\.gg/|discord(?:app)?\.com/invite/)", texto, re.I))

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    if str(message.author.id) in blacklist_global and not eh_dono_id(message.author.id):
        return
    if message.guild and not message.author.guild_permissions.administrator:
        if antilink.get(str(message.guild.id), False) and mensagem_tem_convite(message.content):
            try:
                await message.delete()
                await message.channel.send(f"🚫 {message.author.mention}, convites de outros servidores não são permitidos.",
                                           delete_after=6, allowed_mentions=discord.AllowedMentions.none())
            except discord.Forbidden:
                log.warning("Sem permissão para apagar convite.")
            return
    if bot.user is None or bot.user not in message.mentions:
        await bot.process_commands(message)
        return
    ctx = await bot.get_context(message)
    if ctx.valid:
        await bot.invoke(ctx)
        return
    texto = limpar_mencao_bot(message.content)
    if message.guild is None:
        return await responder_conversa(message, texto)
    if texto.casefold() in {"ajuda", "help", "comandos"}:
        return await message.reply("📚 A ajuda agora está disponível somente pelo comando `/ajuda`.", mention_author=False)
    restante = segundos_restantes()
    if restante is not None and restante <= 0:
        return
    if not servidor_ativo(message.guild.id):
        return await message.reply("⏸️ Ainda não fui ativado neste servidor. O dono deve usar `@SOMBRA AI ativar`.", mention_author=False)
    if manutencoes.get(str(message.guild.id), False) and not message.author.guild_permissions.administrator:
        return await message.reply("🛠️ Estou em manutenção neste servidor.", mention_author=False)
    await responder_conversa(message, texto)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        await responder(ctx, "Comando não encontrado. Use `@SOMBRA AI economia`, `@SOMBRA AI diversão` ou outro painel de categoria.")
    elif isinstance(error, commands.MissingPermissions):
        await responder(ctx, "❌ Você não tem permissão para usar esse comando.")
    elif isinstance(error, commands.BotMissingPermissions):
        await responder(ctx, "❌ Falta permissão para o SOMBRA AI. Confira o cargo do bot.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await responder(ctx, f"Faltou informar `{error.param.name}`. Consulte o painel da categoria, por exemplo `@SOMBRA AI economia`.")
    elif isinstance(error, commands.BadArgument):
        await responder(ctx, "Não reconheci um argumento. Confira menções, números e cargos.")
    elif isinstance(error, commands.NoPrivateMessage):
        await responder(ctx, "Esse comando só funciona dentro de um servidor.")
    elif isinstance(error, commands.CommandOnCooldown):
        await responder(ctx, f"⏳ Aguarde {tempo_texto(error.retry_after)} para usar novamente.")
    elif isinstance(error, commands.CheckFailure):
        return
    else:
        log.error("Erro no comando: %r", error, exc_info=error)
        await responder(ctx, "Ocorreu um erro inesperado. Confira o console do Termux.")

# ================= CONTROLE DO BOT =================

@bot.command(name="time", aliases=["tempo"])
async def time_cmd(ctx, valor: str = None):
    if not await eh_dono(ctx):
        return await responder(ctx, "🔒 Somente o dono configurado no arquivo pode usar este comando.")
    if valor is None or valor.lower() == "status":
        restante = segundos_restantes()
        estado = "Sem limite" if restante is None else ("⛔ Prazo encerrado" if restante == 0 else f"Restam **{tempo_texto(restante)}**")
        return await responder(ctx, embed=criar_embed("⏱️ Tempo global", estado))
    try:
        segundos = converter_tempo(valor)
    except ValueError as erro:
        return await responder(ctx, f"❌ {erro}\nExemplos: `@SOMBRA AI time 30m`, `2h`, `1d`, `off`.")
    if segundos == 0:
        tempo_global["expira"] = None
        salvar(ARQ_TEMPO, tempo_global)
        return await responder(ctx, "♾️ Limite de tempo removido.")
    tempo_global["expira"] = agora().timestamp() + segundos
    salvar(ARQ_TEMPO, tempo_global)
    await responder(ctx, embed=criar_embed("✅ Tempo configurado",
        f"O SOMBRA AI ficará disponível por **{tempo_texto(segundos)}**. Ao terminar, os comandos serão bloqueados."))

@bot.command(name="ativar")
async def ativar(ctx):
    if not await eh_dono(ctx):
        return await responder(ctx, "🔒 Somente o dono do SOMBRA AI pode ativar o bot.")
    ativos[str(ctx.guild.id)] = True
    salvar(ARQ_ATIVOS, ativos)
    await responder(ctx, embed=criar_embed("✅ SOMBRA AI ativado", "O bot está liberado neste servidor.", discord.Color.green()))

@bot.command(name="desativar")
async def desativar(ctx):
    if not await eh_dono(ctx):
        return await responder(ctx, "🔒 Somente o dono do SOMBRA AI pode desativar o bot.")
    ativos[str(ctx.guild.id)] = False
    salvar(ARQ_ATIVOS, ativos)
    await responder(ctx, "⏸️ SOMBRA AI desativado neste servidor pelo dono do bot.")

@bot.command(name="status")
async def status(ctx):
    restante = segundos_restantes()
    prazo = "Sem limite" if restante is None else ("Expirado" if restante == 0 else tempo_texto(restante))
    servidor = "DM" if ctx.guild is None else ("ATIVO" if servidor_ativo(ctx.guild.id) else "DESATIVADO")
    manut = "N/A" if ctx.guild is None else ("SIM" if manutencoes.get(str(ctx.guild.id), False) else "NÃO")
    await responder(ctx, embed=criar_embed("📊 Status do SOMBRA AI",
        f"Servidor: **{servidor}**\nManutenção: **{manut}**\nTempo global: **{prazo}**"))

@bot.command(name="ping")
async def ping(ctx):
    await responder(ctx, embed=criar_embed("🏓 Pong!", f"Latência: **{round(bot.latency * 1000)} ms**", discord.Color.green()))

@bot.command(name="botinfo", aliases=["infobot", "sobre"])
async def botinfo(ctx):
    e = criar_embed("🤖 SOMBRA AI", "Bot de moderação, utilidades, diversão, comunidade e economia.")
    e.add_field(name="Biblioteca", value=f"discord.py {discord.__version__}", inline=True)
    e.add_field(name="Servidores", value=str(len(bot.guilds)), inline=True)
    e.add_field(name="Comandos", value=str(len(bot.commands)), inline=True)
    if bot.user:
        e.set_thumbnail(url=bot.user.display_avatar.url)
    await responder(ctx, embed=e)

# ============== PAINÉIS DIRETOS POR CATEGORIA ==============
# Não existe comando geral help/ajuda. Cada categoria abre seu próprio painel.

@bot.command(name="diversao", aliases=["diversão"])
async def painel_diversao(ctx):
    await responder(ctx, embed=criar_embed("🎉 PAINEL • DIVERSÃO",
        "`dado [lados]` — rola um dado\n`moeda` — cara ou coroa\n"
        "`escolher opção 1 | opção 2` — escolhe uma opção\n`8ball pergunta` — resposta divertida\n"
        "`ship @pessoa @pessoa` — compatibilidade de brincadeira\n`abraço @membro` — abraço virtual\n"
        "`beijar @membro` — beijo virtual\n`piada` — conta uma piada\n`rate @membro` — nota de brincadeira"))

@bot.command(name="moderacao", aliases=["moderação", "mod"])
async def painel_moderacao(ctx):
    await responder(ctx, embed=criar_embed("🛡️ PAINEL • MODERAÇÃO",
        "`banir @membro [motivo]` | `unban ID` | `expulsar @membro [motivo]`\n"
        "`timeout @membro minutos [motivo]` | `desmutar @membro`\n`limpar quantidade` | `lock` | `unlock` | `slowmode segundos`\n"
        "`aviso @membro motivo` | `avisos @membro` | `limparavisos @membro`\n"
        "`manutencao on/off/status` | `antilink on/off/status`"))

@bot.command(name="membro", aliases=["painelmembro"])
async def painel_membro(ctx):
    await responder(ctx, embed=criar_embed("👥 PAINEL • MEMBROS",
        "`userinfo [@membro]` — perfil\n`avatar [@membro]` — avatar\n"
        "`membrocount` — total de membros\n`serverinfo` — informações do servidor\n"
        "`nick @membro apelido`\n`darcargo @membro @cargo` | `tirarcargo @membro @cargo`\n"
        "`saldo [@membro]` — carteira | `rankingespectros` — ranking"))

@bot.command(name="economia", aliases=["eco"])
async def painel_economia(ctx):
    await responder(ctx, embed=criar_embed("👻 PAINEL • ECONOMIA",
        "**Carteira:** `saldo [@membro]`, `diario`, `trabalhar`, `transferir @membro quantidade`, `rankingespectros`\n"
        "**Apostas (Espectros virtuais):**\n"
        "`apostar quantidade` — aposta simples\n`mines bombas aposta` — Mines interativo 5×5 (1 a 20 bombas)\n"
        "`dice quantidade número` — adivinhe de 1 a 6\n`coinflip quantidade cara/coroa`\n"
        "`roleta quantidade vermelho/preto/verde`\n`double quantidade vermelho/preto/branco`\n"
        "`slots quantidade` — caça-níquel\n`crash quantidade` — multiplicador aleatório\n"
        "**Dono:** `addespectros @membro quantidade` | `removerespectros @membro quantidade`\n"
        "Todos os jogos exigem aposta e usam apenas Espectros virtuais."))

@bot.command(name="comunidade", aliases=["painelcomunidade"])
async def painel_comunidade(ctx):
    await responder(ctx, embed=criar_embed("📢 PAINEL • COMUNIDADE",
        "`divulgar texto` — publicar anúncio\n`enquete pergunta | opção 1 | opção 2` — enquete\n"
        "`sorteio prêmio | segundos | vencedores` — sorteio\n`drop prêmio` — drop por reação\n"
        "`sugestao texto` — enviar sugestão\n`convite` — criar convite\n`dizer texto` — publicar como bot"))

@bot.command(name="dono")
async def painel_dono(ctx):
    if not await eh_dono(ctx):
        return await responder(ctx, "🔒 Esta categoria é exclusiva do dono do bot.")
    await responder(ctx, embed=criar_embed("👑 PAINEL • DONO",
        "`ativar` / `desativar` — controle por servidor\n`time 2h` — prazo global\n"
        "`addespectros @membro quantidade` — creditar\n`removerespectros @membro quantidade` — remover"))

# ================= MODERAÇÃO =================

@bot.command(name="banir", aliases=["ban"])
@commands.has_permissions(ban_members=True)
@commands.bot_has_permissions(ban_members=True)
async def banir(ctx, membro: discord.Member, *, motivo="Não informado"):
    if await hierarquia(ctx, membro):
        await membro.ban(reason=f"{ctx.author}: {motivo}")
        await responder(ctx, f"🔨 {membro} foi banido. Motivo: {motivo}")

@bot.command(name="expulsar", aliases=["kick"])
@commands.has_permissions(kick_members=True)
@commands.bot_has_permissions(kick_members=True)
async def expulsar(ctx, membro: discord.Member, *, motivo="Não informado"):
    if await hierarquia(ctx, membro):
        await membro.kick(reason=f"{ctx.author}: {motivo}")
        await responder(ctx, f"👢 {membro} foi expulso. Motivo: {motivo}")

@bot.command(name="timeout", aliases=["mutar"])
@commands.has_permissions(moderate_members=True)
@commands.bot_has_permissions(moderate_members=True)
async def timeout_cmd(ctx, membro: discord.Member, minutos: int, *, motivo="Não informado"):
    if not 1 <= minutos <= 40320:
        return await responder(ctx, "Use de 1 a 40320 minutos (máximo 28 dias).")
    if await hierarquia(ctx, membro):
        await membro.timeout(timedelta(minutes=minutos), reason=f"{ctx.author}: {motivo}")
        await responder(ctx, f"🔇 Timeout aplicado em {membro.mention} por {minutos} minuto(s).")

@bot.command(name="desmutar", aliases=["untimeout"])
@commands.has_permissions(moderate_members=True)
@commands.bot_has_permissions(moderate_members=True)
async def desmutar(ctx, membro: discord.Member):
    if await hierarquia(ctx, membro):
        await membro.timeout(None, reason=f"Removido por {ctx.author}")
        await responder(ctx, f"🔊 Timeout removido de {membro.mention}.")

@bot.command(name="unban", aliases=["desbanir"])
@commands.has_permissions(ban_members=True)
async def unban(ctx, usuario_id: int, *, motivo="Não informado"):
    try:
        usuario = await bot.fetch_user(usuario_id)
        await ctx.guild.unban(usuario, reason=f"{ctx.author}: {motivo}")
        await responder(ctx, f"✅ {usuario} foi desbanido. Motivo: {motivo}")
    except discord.NotFound:
        await responder(ctx, "Não encontrei esse usuário na lista de banidos.")

@bot.command(name="limpar", aliases=["clear", "purge"])
@commands.has_permissions(manage_messages=True)
@commands.bot_has_permissions(manage_messages=True, read_message_history=True)
async def limpar(ctx, quantidade: int):
    if not 1 <= quantidade <= 100:
        return await responder(ctx, "Escolha de 1 a 100 mensagens.")
    apagadas = await ctx.channel.purge(limit=quantidade + 1)
    aviso = await ctx.send(f"🧹 {max(0, len(apagadas)-1)} mensagens apagadas.")
    await asyncio.sleep(4)
    try: await aviso.delete()
    except discord.HTTPException: pass

@bot.command(name="lock", aliases=["trancar", "bloquear"])
@commands.has_permissions(manage_channels=True)
@commands.bot_has_permissions(manage_channels=True)
async def lock(ctx):
    ow = ctx.channel.overwrites_for(ctx.guild.default_role)
    ow.send_messages = False
    await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=ow)
    await responder(ctx, "🔒 Canal bloqueado para @everyone.")

@bot.command(name="unlock", aliases=["destrancar", "desbloquear"])
@commands.has_permissions(manage_channels=True)
@commands.bot_has_permissions(manage_channels=True)
async def unlock(ctx):
    ow = ctx.channel.overwrites_for(ctx.guild.default_role)
    ow.send_messages = None
    await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=ow)
    await responder(ctx, "🔓 Canal desbloqueado.")

@bot.command(name="slowmode", aliases=["modolento"])
@commands.has_permissions(manage_channels=True)
async def slowmode(ctx, segundos: int):
    if not 0 <= segundos <= 21600:
        return await responder(ctx, "Use de 0 a 21600 segundos.")
    await ctx.channel.edit(slowmode_delay=segundos)
    await responder(ctx, f"🐢 Slowmode definido para {segundos} segundo(s).")

@bot.command(name="aviso", aliases=["warn"])
@commands.has_permissions(moderate_members=True)
async def aviso(ctx, membro: discord.Member, *, motivo="Não informado"):
    chave = f"{ctx.guild.id}:{membro.id}"
    avisos.setdefault(chave, []).append({"motivo": motivo[:500], "moderador": str(ctx.author),
                                         "data": agora().strftime("%d/%m/%Y %H:%M UTC")})
    salvar(ARQ_AVISOS, avisos)
    await responder(ctx, f"⚠️ Advertência registrada para {membro.mention}. Total: {len(avisos[chave])}.")

@bot.command(name="avisos", aliases=["warnings"])
@commands.has_permissions(moderate_members=True)
async def ver_avisos(ctx, membro: discord.Member):
    lista = avisos.get(f"{ctx.guild.id}:{membro.id}", [])
    if not lista: return await responder(ctx, f"{membro.mention} não tem advertências.")
    linhas = [f"**{i}.** {a.get('motivo','Sem motivo')} — {a.get('data','Sem data')}" for i, a in enumerate(lista[-10:], 1)]
    await responder(ctx, embed=criar_embed(f"⚠️ Advertências de {membro}", "\n".join(linhas)))

@bot.command(name="limparavisos", aliases=["resetavisos"])
@commands.has_permissions(administrator=True)
async def limparavisos(ctx, membro: discord.Member):
    avisos.pop(f"{ctx.guild.id}:{membro.id}", None)
    salvar(ARQ_AVISOS, avisos)
    await responder(ctx, f"🧽 Advertências de {membro.mention} removidas.")

@bot.command(name="manutencao", aliases=["manutenção"])
@commands.has_permissions(administrator=True)
async def manutencao(ctx, estado="status"):
    chave, estado = str(ctx.guild.id), estado.lower()
    if estado in ("on", "ligar", "ativar"):
        manutencoes[chave] = True
        salvar(ARQ_MANUTENCAO, manutencoes)
        return await responder(ctx, "🛠️ Manutenção ativada. Apenas administradores poderão usar comandos.")
    if estado in ("off", "desligar", "desativar"):
        manutencoes[chave] = False
        salvar(ARQ_MANUTENCAO, manutencoes)
        return await responder(ctx, "✅ Manutenção desativada.")
    await responder(ctx, f"🛠️ Manutenção: **{'ATIVADA' if manutencoes.get(chave, False) else 'DESATIVADA'}**.")

@bot.command(name="antilink")
@commands.has_permissions(administrator=True)
async def antilink_cmd(ctx, estado="status"):
    chave, estado = str(ctx.guild.id), estado.lower()
    if estado in ("on", "ligar", "ativar"):
        antilink[chave] = True
        salvar(ARQ_ANTILINK, antilink)
        return await responder(ctx, "🛡️ Antilink ativado. Convites de outros servidores serão removidos.")
    if estado in ("off", "desligar", "desativar"):
        antilink[chave] = False
        salvar(ARQ_ANTILINK, antilink)
        return await responder(ctx, "✅ Antilink desativado.")
    await responder(ctx, f"🛡️ Antilink: **{'ATIVADO' if antilink.get(chave, False) else 'DESATIVADO'}**.")

# ================= INFORMAÇÕES E MEMBROS =================

@bot.command(name="serverinfo", aliases=["serverinfor", "servidor"])
async def serverinfo(ctx):
    g = ctx.guild
    e = criar_embed(f"🌐 {g.name}")
    if g.icon: e.set_thumbnail(url=g.icon.url)
    e.add_field(name="Dono", value=g.owner.mention if g.owner else "Não identificado", inline=True)
    e.add_field(name="ID", value=str(g.id), inline=True)
    e.add_field(name="Membros", value=str(g.member_count), inline=True)
    e.add_field(name="Canais", value=str(len(g.channels)), inline=True)
    e.add_field(name="Cargos", value=str(len(g.roles)), inline=True)
    e.add_field(name="Criado em", value=discord.utils.format_dt(g.created_at, style="D"), inline=True)
    await responder(ctx, embed=e)

@bot.command(name="userinfo", aliases=["userinfor", "perfil"])
async def userinfo(ctx, membro: discord.Member = None):
    membro = membro or ctx.author
    e = criar_embed(f"👤 Perfil de {membro}")
    e.set_thumbnail(url=membro.display_avatar.url)
    e.add_field(name="ID", value=str(membro.id), inline=True)
    e.add_field(name="Apelido", value=membro.nick or "Nenhum", inline=True)
    e.add_field(name="Conta criada", value=discord.utils.format_dt(membro.created_at, style="D"), inline=True)
    e.add_field(name="Entrou no servidor", value=discord.utils.format_dt(membro.joined_at, style="D") if membro.joined_at else "?", inline=True)
    e.add_field(name="Cargo mais alto", value=membro.top_role.mention, inline=True)
    await responder(ctx, embed=e)

@bot.command(name="avatar", aliases=["foto", "pfp"])
async def avatar(ctx, membro: discord.Member = None):
    membro = membro or ctx.author
    e = criar_embed(f"🖼️ Avatar de {membro}")
    e.set_image(url=membro.display_avatar.url)
    await responder(ctx, embed=e)

@bot.command(name="membrocount", aliases=["membros"])
async def membrocount(ctx):
    await responder(ctx, f"👥 O servidor tem **{ctx.guild.member_count}** membros.")

@bot.command(name="nick", aliases=["apelido"])
@commands.has_permissions(manage_nicknames=True)
@commands.bot_has_permissions(manage_nicknames=True)
async def nick(ctx, membro: discord.Member, *, novo: str):
    if await hierarquia(ctx, membro):
        await membro.edit(nick=novo[:32], reason=f"Alterado por {ctx.author}")
        await responder(ctx, f"✏️ Apelido de {membro.mention} alterado.")

@bot.command(name="darcargo", aliases=["addrole"])
@commands.has_permissions(manage_roles=True)
@commands.bot_has_permissions(manage_roles=True)
async def darcargo(ctx, membro: discord.Member, cargo: discord.Role):
    if cargo >= ctx.guild.me.top_role or (ctx.author.id != ctx.guild.owner_id and cargo >= ctx.author.top_role):
        return await responder(ctx, "A hierarquia dos cargos não permite essa ação.")
    await membro.add_roles(cargo, reason=f"Adicionado por {ctx.author}")
    await responder(ctx, f"✅ {cargo.mention} adicionado a {membro.mention}.")

@bot.command(name="tirarcargo", aliases=["removercargo", "delrole"])
@commands.has_permissions(manage_roles=True)
@commands.bot_has_permissions(manage_roles=True)
async def tirarcargo(ctx, membro: discord.Member, cargo: discord.Role):
    if cargo >= ctx.guild.me.top_role or (ctx.author.id != ctx.guild.owner_id and cargo >= ctx.author.top_role):
        return await responder(ctx, "A hierarquia dos cargos não permite essa ação.")
    await membro.remove_roles(cargo, reason=f"Removido por {ctx.author}")
    await responder(ctx, f"✅ {cargo.mention} removido de {membro.mention}.")

# ================= DIVULGAÇÃO, ENQUETES, SORTEIOS E DROPS =================

@bot.command(name="divulgar", aliases=["anunciar", "anuncio", "divulgação"])
@commands.has_permissions(manage_messages=True)
async def divulgar(ctx, *, texto: str):
    if len(texto) > 4000: return await responder(ctx, "A divulgação deve ter no máximo 4000 caracteres.")
    e = criar_embed("📢 DIVULGAÇÃO", texto, discord.Color.gold())
    e.add_field(name="Publicado por", value=ctx.author.mention)
    await ctx.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
    try: await ctx.message.delete()
    except discord.HTTPException: pass

@bot.command(name="enquete", aliases=["poll"])
@commands.has_permissions(manage_messages=True)
async def enquete(ctx, *, texto: str):
    partes = [p.strip() for p in texto.split("|")]
    if len(partes) < 3 or len(partes) > 11:
        return await responder(ctx, "Use: `@SOMBRA AI enquete Pergunta | Opção 1 | Opção 2` (até 10 opções).")
    emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    e = criar_embed(f"📊 {partes[0][:250]}")
    for i, opcao in enumerate(partes[1:]): e.add_field(name=emojis[i], value=opcao[:250], inline=False)
    msg = await ctx.send(embed=e)
    for emoji in emojis[:len(partes)-1]: await msg.add_reaction(emoji)

@bot.command(name="sorteio", aliases=["sortear", "giveaway"])
@commands.has_permissions(manage_guild=True)
async def sorteio(ctx, *, argumentos="Prêmio surpresa"):
    partes = [p.strip() for p in argumentos.split("|")]
    premio = partes[0][:300]
    try:
        duracao = max(10, min(int(partes[1]), 604800)) if len(partes) > 1 else 60
        vencedores = max(1, min(int(partes[2]), 10)) if len(partes) > 2 else 1
    except ValueError:
        return await responder(ctx, "Formato: `sorteio prêmio | segundos | vencedores`.")
    e = criar_embed("🎉 SORTEIO ABERTO!", f"**Prêmio:** {premio}\n**Duração:** {tempo_texto(duracao)}\n**Vencedores:** {vencedores}\n\nReaja com 🎉 para participar!", discord.Color.gold())
    msg = await ctx.send(embed=e)
    await msg.add_reaction("🎉")
    await asyncio.sleep(duracao)
    try:
        mensagem = await ctx.channel.fetch_message(msg.id)
        reacao = discord.utils.get(mensagem.reactions, emoji="🎉")
        participantes = []
        if reacao:
            async for usuario in reacao.users():
                if not usuario.bot: participantes.append(usuario)
        if not participantes:
            return await ctx.send(f"🎉 O sorteio de **{premio}** terminou sem participantes.")
        escolhidos = random.sample(participantes, min(vencedores, len(participantes)))
        await ctx.send(f"🏆 Sorteio encerrado! Prêmio: **{premio}**\nVencedor(es): {', '.join(u.mention for u in escolhidos)}")
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        log.exception("Não foi possível finalizar o sorteio.")

drops_ativos = {}

@bot.command(name="drop", aliases=["dropitem"])
@commands.has_permissions(manage_messages=True)
async def drop(ctx, *, item="Prêmio surpresa"):
    e = criar_embed("🎁 DROP LIBERADO!", f"**Prêmio:** {item[:500]}\n\nReaja com 🎁. A primeira pessoa elegível ganha!", discord.Color.gold())
    msg = await ctx.send(embed=e)
    drops_ativos[msg.id] = {"guild": ctx.guild.id, "item": item[:500], "ganho": False}
    await msg.add_reaction("🎁")

@bot.event
async def on_raw_reaction_add(payload):
    if bot.user is None or payload.user_id == bot.user.id: return
    info = drops_ativos.get(payload.message_id)
    if not info or info["ganho"] or str(payload.emoji) != "🎁": return
    guild = bot.get_guild(payload.guild_id) if payload.guild_id else None
    membro = guild.get_member(payload.user_id) if guild else None
    if not membro or membro.bot: return
    info["ganho"] = True
    canal = guild.get_channel(payload.channel_id)
    if canal: await canal.send(f"🎉 {membro.mention} pegou o drop **{info['item']}**!")
    drops_ativos.pop(payload.message_id, None)

# ================= DIVERSÃO =================

@bot.command(name="dado", aliases=["rolar"])
async def dado(ctx, lados: int = 6):
    if not 2 <= lados <= 1000: return await responder(ctx, "O dado pode ter de 2 a 1000 lados.")
    await responder(ctx, embed=criar_embed("🎲 Resultado", f"{ctx.author.mention} tirou **{random.randint(1, lados)}** em um dado de **{lados}** lados."))

@bot.command(name="moeda")
async def moeda(ctx):
    await responder(ctx, f"🪙 Resultado: **{random.choice(['CARA', 'COROA'])}**!")

@bot.command(name="escolher")
async def escolher(ctx, *, opcoes: str):
    lista = [x.strip() for x in opcoes.split("|") if x.strip()]
    if len(lista) < 2: return await responder(ctx, "Informe pelo menos duas opções separadas por |.")
    await responder(ctx, f"🤔 Eu escolho: **{random.choice(lista)[:500]}**")

@bot.command(name="8ball", aliases=["bola8"])
async def bola8(ctx, *, pergunta: str):
    respostas = ["Com certeza!", "Acho que sim.", "Não conte com isso.", "Tente novamente mais tarde.", "As chances são boas.", "Minha resposta é não.", "Tudo indica que sim."]
    await responder(ctx, f"🎱 **Pergunta:** {pergunta[:700]}\n**Resposta:** {random.choice(respostas)}")

@bot.command(name="piada")
async def piada(ctx):
    await responder(ctx, random.choice([
        "Por que o computador foi ao médico? Porque estava com vírus! 😂",
        "O que o zero disse para o oito? Belo cinto! 😂",
        "Por que o livro de matemática ficou triste? Porque tinha muitos problemas! 😂",
        "Qual é o cúmulo da velocidade? Fechar a gaveta e guardar a chave dentro! 😂"
    ]))

@bot.command(name="ship")
async def ship(ctx, pessoa1: discord.Member, pessoa2: discord.Member = None):
    pessoa2 = pessoa2 or ctx.author
    pct = random.randint(0, 100)
    barra = "❤️" * (pct // 10) + "🖤" * (10 - pct // 10)
    await responder(ctx, embed=criar_embed("💘 Compatibilidade", f"{pessoa1.mention} + {pessoa2.mention}\n\n{barra}\n**{pct}%** (só por diversão!)."))

@bot.command(name="abraço", aliases=["abraco"])
async def abraco(ctx, membro: discord.Member):
    await responder(ctx, f"🫂 {ctx.author.mention} mandou um abraço para {membro.mention}!")

@bot.command(name="beijar")
async def beijar(ctx, membro: discord.Member):
    await responder(ctx, f"😘 {ctx.author.mention} mandou um beijo virtual para {membro.mention}!")

@bot.command(name="rate", aliases=["avaliar"])
async def rate(ctx, membro: discord.Member = None):
    membro = membro or ctx.author
    await responder(ctx, f"⭐ Minha avaliação brincalhona de {membro.mention}: **{random.randint(0, 10)}/10**!")

# ================= ECONOMIA — ESPECTROS =================

def chave_economia(ctx, membro=None):
    alvo = membro or ctx.author
    return f"{ctx.guild.id}:{alvo.id}"

def saldo_espectros(ctx, membro=None):
    return int(economia["saldos"].get(chave_economia(ctx, membro), 0))

def definir_saldo(ctx, membro, valor):
    economia["saldos"][chave_economia(ctx, membro)] = max(0, int(valor))
    salvar(ARQ_ESPECTROS, economia)

@bot.command(name="saldo", aliases=["espectros", "carteira", "balance"])
async def saldo_cmd(ctx, membro: discord.Member = None):
    membro = membro or ctx.author
    await responder(ctx, embed=criar_embed("👻 Carteira de Espectros", f"{membro.mention} possui **{saldo_espectros(ctx, membro):,} Espectros**."))

@bot.command(name="diario", aliases=["daily", "recompensadiaria"])
@commands.cooldown(1, 3, commands.BucketType.user)
async def diario(ctx):
    chave, ts = chave_economia(ctx), agora().timestamp()
    falta = 86400 - (ts - float(economia["diarios"].get(chave, 0)))
    if falta > 0: return await responder(ctx, f"⏳ Volte em **{tempo_texto(falta)}** para sua recompensa diária.")
    premio = random.randint(1, 200)
    definir_saldo(ctx, ctx.author, saldo_espectros(ctx) + premio)
    economia["diarios"][chave] = ts
    salvar(ARQ_ESPECTROS, economia)
    await responder(ctx, embed=criar_embed("🎁 Recompensa diária", f"{ctx.author.mention}, recebeu **{premio} Espectros**!\nSaldo: **{saldo_espectros(ctx):,}**.", discord.Color.green()))

@bot.command(name="trabalhar", aliases=["work"])
@commands.cooldown(1, 3600, commands.BucketType.user)
async def trabalhar(ctx):
    premio = random.randint(20, 100)
    definir_saldo(ctx, ctx.author, saldo_espectros(ctx) + premio)
    await responder(ctx, f"🧰 Você trabalhou e recebeu **{premio} Espectros**. Saldo: **{saldo_espectros(ctx):,}**.")

@bot.command(name="transferir", aliases=["pagar", "pay"])
async def transferir(ctx, membro: discord.Member, quantidade: int):
    if membro.bot or membro.id == ctx.author.id: return await responder(ctx, "Escolha outro membro que não seja um bot.")
    if quantidade <= 0: return await responder(ctx, "A quantidade precisa ser maior que zero.")
    saldo = saldo_espectros(ctx)
    if saldo < quantidade: return await responder(ctx, "❌ Você não tem Espectros suficientes.")
    definir_saldo(ctx, ctx.author, saldo - quantidade)
    definir_saldo(ctx, membro, saldo_espectros(ctx, membro) + quantidade)
    await responder(ctx, f"✅ {ctx.author.mention} transferiu **{quantidade:,} Espectros** para {membro.mention}.")

@bot.command(name="rankingespectros", aliases=["rankeco", "topespectros"])
async def ranking_espectros(ctx):
    prefixo, dados = f"{ctx.guild.id}:", []
    for chave, valor in economia["saldos"].items():
        if chave.startswith(prefixo):
            try: dados.append((int(valor), int(chave.split(":", 1)[1])))
            except (ValueError, TypeError): pass
    dados.sort(reverse=True)
    linhas = []
    for pos, (valor, uid) in enumerate(dados[:10], 1):
        membro = ctx.guild.get_member(uid)
        linhas.append(f"**{pos}.** {membro.display_name if membro else f'Usuário {uid}'} — **{valor:,}** Espectros")
    await responder(ctx, embed=criar_embed("🏆 Ranking de Espectros", "\n".join(linhas) if linhas else "Ainda não há saldos registrados."))

def validar_aposta(ctx, quantidade):
    if quantidade <= 0: return False, "A aposta precisa ser maior que zero."
    saldo = saldo_espectros(ctx)
    if saldo < quantidade: return False, f"Você tem apenas **{saldo:,} Espectros**."
    return True, saldo

def finalizar_aposta(ctx, quantidade, retorno, titulo, detalhe):
    novo = saldo_espectros(ctx) - quantidade + retorno
    definir_saldo(ctx, ctx.author, novo)
    return responder(ctx, embed=criar_embed(titulo, f"{detalhe}\nAposta: **{quantidade:,}**\nRetorno: **{retorno:,}**\nNovo saldo: **{novo:,} Espectros**."))

@bot.command(name="apostar", aliases=["apostarespectros"])
async def apostar_espectros(ctx, quantidade: int):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    ganhou = random.random() < 0.45
    retorno = quantidade * 2 if ganhou else 0
    await finalizar_aposta(ctx, quantidade, retorno, "🎰 Aposta simples",
                            "🎉 Você ganhou!" if ganhou else "💀 Você perdeu a aposta.")

@bot.command(name="dice")
async def dice_aposta(ctx, quantidade: int, numero: int):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    if not 1 <= numero <= 6: return await responder(ctx, "Escolha um número de 1 a 6. Ex.: `@SOMBRA AI dice 500 4`.")
    resultado = random.randint(1, 6)
    await finalizar_aposta(ctx, quantidade, quantidade * 5 if numero == resultado else 0,
                           "🎲 Dice", f"Número sorteado: **{resultado}**. " + ("Você acertou!" if numero == resultado else "Você errou."))

@bot.command(name="coinflip", aliases=["moedaaposta"])
async def coinflip(ctx, quantidade: int, escolha: str):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    escolha = escolha.lower()
    if escolha not in ("cara", "coroa"): return await responder(ctx, "Escolha `cara` ou `coroa`.")
    resultado = random.choice(["cara", "coroa"])
    await finalizar_aposta(ctx, quantidade, int(quantidade * 1.9) if escolha == resultado else 0,
                           "🪙 Coinflip", f"Resultado: **{resultado.upper()}**. " + ("Você ganhou!" if escolha == resultado else "Você perdeu."))

@bot.command(name="roleta")
async def roleta_aposta(ctx, quantidade: int, escolha: str):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    escolha = escolha.lower()
    if escolha not in ("vermelho", "preto", "verde"): return await responder(ctx, "Escolha `vermelho`, `preto` ou `verde`.")
    resultado = random.choices(["vermelho", "preto", "verde"], weights=[18, 18, 1], k=1)[0]
    mult = 14 if resultado == "verde" else 2
    retorno = quantidade * mult if escolha == resultado else 0
    await finalizar_aposta(ctx, quantidade, retorno, "🎡 Roleta", f"Resultado: **{resultado.upper()}**. " + ("Você ganhou!" if retorno else "Você perdeu."))

@bot.command(name="double")
async def double_aposta(ctx, quantidade: int, escolha: str):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    escolha = escolha.lower()
    if escolha not in ("vermelho", "preto", "branco"): return await responder(ctx, "Escolha `vermelho`, `preto` ou `branco`.")
    resultado = random.choices(["vermelho", "preto", "branco"], weights=[47, 47, 6], k=1)[0]
    mult = 14 if resultado == "branco" else 2
    retorno = quantidade * mult if escolha == resultado else 0
    await finalizar_aposta(ctx, quantidade, retorno, "🎯 Double", f"Resultado: **{resultado.upper()}**. " + ("Você ganhou!" if retorno else "Você perdeu."))

@bot.command(name="slots")
async def slots_aposta(ctx, quantidade: int):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    simbolos = ["🍒", "🍋", "🍇", "⭐", "7️⃣"]
    rolos = [random.choice(simbolos) for _ in range(3)]
    iguais = len(set(rolos)) == 1
    par = len(set(rolos)) == 2
    mult = 8 if iguais else (1.5 if par else 0)
    retorno = int(quantidade * mult)
    await finalizar_aposta(ctx, quantidade, retorno, "🎰 Slots", f"{' | '.join(rolos)}\n" + ("JACKPOT!" if iguais else "Par!" if par else "Não foi dessa vez."))

# Cada jogador pode manter apenas uma partida Mines ativa por servidor.
mines_ativos = {}

class MinesGame:
    def __init__(self, ctx, bombas, aposta):
        self.ctx = ctx
        self.bombas = bombas
        self.aposta = aposta
        self.posicoes_bombas = set(random.sample(range(25), bombas))
        self.reveladas = set()
        self.encerrado = False
        self.retorno = 0
        self.chave = (ctx.guild.id, ctx.author.id)
        self.board_message = None
        self.cash_message = None
        self.board_view = MinesBoardView(self)
        self.cash_view = MinesCashView(self)

    @property
    def diamantes_abertos(self):
        return sum(1 for p in self.reveladas if p not in self.posicoes_bombas)

    @property
    def multiplicador(self):
        k = self.diamantes_abertos
        if k == 0:
            return 1.0
        seguros = 25 - self.bombas
        probabilidade = 1.0
        for i in range(k):
            probabilidade *= (seguros - i) / (25 - i)
        return 0.97 / probabilidade

    @property
    def premio_atual(self):
        return int(self.aposta * self.multiplicador)

    def embed(self, final=False, explodiu=False):
        if explodiu:
            estado = "💥 **Você encontrou uma bomba e perdeu a aposta!**"
        elif final:
            estado = f"💰 **Partida encerrada. Retorno: {self.retorno:,} Espectros.**"
        else:
            estado = "Escolha uma casa na grade. Se encontrar uma bomba, perde a aposta. Você pode sacar quando quiser."
        e = criar_embed("💣 MINES • CAMPO 5×5", estado)
        e.add_field(name="Bombas", value=str(self.bombas), inline=True)
        e.add_field(name="Diamantes", value=f"{self.diamantes_abertos}/{25-self.bombas}", inline=True)
        e.add_field(name="Aposta", value=f"{self.aposta:,} Espectros", inline=True)
        if not explodiu:
            e.add_field(name="Multiplicador atual", value=f"{self.multiplicador:.2f}x", inline=True)
            e.add_field(name="Saque possível", value=f"{self.premio_atual:,} Espectros", inline=True)
        return e

    async def atualizar_mensagens(self, explodiu=False, final=False):
        if self.board_message:
            try:
                await self.board_message.edit(embed=self.embed(final=final, explodiu=explodiu), view=self.board_view)
            except discord.HTTPException:
                pass
        if self.cash_message:
            try:
                texto = ("💥 A partida terminou: você encontrou uma bomba." if explodiu else
                         f"✅ Partida encerrada. Retorno creditado: **{self.retorno:,} Espectros**." if final else
                         f"💰 Saque disponível: **{self.premio_atual:,} Espectros**.")
                await self.cash_message.edit(content=texto, view=self.cash_view)
            except discord.HTTPException:
                pass

    async def sacar(self):
        if self.encerrado:
            return
        self.encerrado = True
        self.retorno = self.premio_atual
        definir_saldo(self.ctx, self.ctx.author, saldo_espectros(self.ctx) + self.retorno)
        mines_ativos.pop(self.chave, None)
        self.board_view.desativar_todos()
        self.cash_view.desativar_todos()
        await self.atualizar_mensagens(final=True)

    async def explodir(self):
        if self.encerrado:
            return
        self.encerrado = True
        self.retorno = 0
        mines_ativos.pop(self.chave, None)
        self.board_view.revelar_tudo()
        self.cash_view.desativar_todos()
        await self.atualizar_mensagens(explodiu=True)

    async def expirar(self):
        # Se o jogador sair ou esquecer a partida, o bot saca automaticamente.
        if not self.encerrado:
            await self.sacar()

class MinesBoardView(discord.ui.View):
    def __init__(self, game):
        super().__init__(timeout=300)
        self.game = game
        self.botoes = []
        for posicao in range(25):
            botao = discord.ui.Button(emoji="❔", style=discord.ButtonStyle.secondary,
                                      row=posicao // 5, custom_id=f"mines_{game.ctx.author.id}_{posicao}")
            async def callback(interaction, pos=posicao, item=botao):
                if interaction.user.id != game.ctx.author.id:
                    return await interaction.response.send_message("⛔ Esta partida não é sua.", ephemeral=True)
                if game.encerrado or pos in game.reveladas:
                    return await interaction.response.send_message("Esta casa já foi aberta ou a partida terminou.", ephemeral=True)
                game.reveladas.add(pos)
                item.disabled = True
                if pos in game.posicoes_bombas:
                    await interaction.response.defer()
                    await game.explodir()
                    return
                item.emoji = "💎"
                item.style = discord.ButtonStyle.success
                if game.diamantes_abertos >= 25 - game.bombas:
                    await interaction.response.defer()
                    await game.sacar()
                    return
                await interaction.response.defer()
                await game.atualizar_mensagens()
            botao.callback = callback
            self.botoes.append(botao)
            self.add_item(botao)

    def desativar_todos(self):
        for botao in self.botoes:
            botao.disabled = True

    def revelar_tudo(self):
        for pos, botao in enumerate(self.botoes):
            botao.disabled = True
            botao.emoji = "💣" if pos in self.game.posicoes_bombas else ("💎" if pos in self.game.reveladas else "▫️")
            botao.style = discord.ButtonStyle.danger if pos in self.game.posicoes_bombas else discord.ButtonStyle.success

    async def on_timeout(self):
        await self.game.expirar()

class MinesCashView(discord.ui.View):
    def __init__(self, game):
        super().__init__(timeout=300)
        self.game = game
        botao = discord.ui.Button(label="Sacar ganhos", emoji="💰", style=discord.ButtonStyle.success)
        async def callback(interaction):
            if interaction.user.id != game.ctx.author.id:
                return await interaction.response.send_message("⛔ Esta partida não é sua.", ephemeral=True)
            if game.encerrado:
                return await interaction.response.send_message("Esta partida já terminou.", ephemeral=True)
            await interaction.response.defer()
            await game.sacar()
        botao.callback = callback
        self.botao_sacar = botao
        self.add_item(botao)

    def desativar_todos(self):
        self.botao_sacar.disabled = True

    async def on_timeout(self):
        await self.game.expirar()

@bot.command(name="mines")
async def mines(ctx, bombas: int, aposta: int):
    if not 1 <= bombas <= 20:
        return await responder(ctx, "💣 Escolha de **1 a 20 bombas**. Exemplo: `@SOMBRA AI mines 5 500`.")
    ok, saldo = validar_aposta(ctx, aposta)
    if not ok:
        return await responder(ctx, saldo)
    chave = (ctx.guild.id, ctx.author.id)
    if chave in mines_ativos:
        return await responder(ctx, "Você já tem uma partida Mines ativa neste servidor. Termine ou aguarde ela expirar.")

    # A aposta é debitada no início. Ao sacar, o retorno é creditado; ao explodir, ela é perdida.
    definir_saldo(ctx, ctx.author, saldo - aposta)
    jogo = MinesGame(ctx, bombas, aposta)
    mines_ativos[chave] = jogo
    jogo.board_message = await ctx.send(embed=jogo.embed(), view=jogo.board_view)
    jogo.cash_message = await ctx.send(
        f"💰 Saque disponível: **{jogo.premio_atual:,} Espectros**. Clique abaixo para encerrar a partida e receber o valor.",
        view=jogo.cash_view
    )

@bot.command(name="crash")
async def crash(ctx, quantidade: int):
    ok, saldo = validar_aposta(ctx, quantidade)
    if not ok: return await responder(ctx, saldo)
    multiplicador = round(random.uniform(0, 4), 2)
    retorno = int(quantidade * multiplicador) if multiplicador >= 1 else 0
    await finalizar_aposta(ctx, quantidade, retorno, "📈 Crash",
                           f"O multiplicador parou em **{multiplicador:.2f}x**. " + ("Você saiu no lucro!" if retorno > quantidade else "A aposta foi perdida."))

@bot.command(name="addespectros", aliases=["adicionarespectros", "giveespectros"])
async def add_espectros(ctx, membro: discord.Member, quantidade: int):
    if not await eh_dono(ctx): return await responder(ctx, "🔒 Somente o dono global pode adicionar Espectros.")
    if quantidade <= 0 or quantidade > 1_000_000_000: return await responder(ctx, "Informe uma quantidade entre 1 e 1.000.000.000.")
    novo = saldo_espectros(ctx, membro) + quantidade
    definir_saldo(ctx, membro, novo)
    await responder(ctx, f"👑 Foram adicionados **{quantidade:,} Espectros** para {membro.mention}. Novo saldo: **{novo:,}**.")

@bot.command(name="removerespectros", aliases=["takeespectros"])
async def remover_espectros(ctx, membro: discord.Member, quantidade: int):
    if not await eh_dono(ctx): return await responder(ctx, "🔒 Somente o dono global pode remover Espectros.")
    if quantidade <= 0: return await responder(ctx, "Informe uma quantidade maior que zero.")
    novo = max(0, saldo_espectros(ctx, membro) - quantidade)
    definir_saldo(ctx, membro, novo)
    await responder(ctx, f"👑 Saldo de {membro.mention} atualizado para **{novo:,} Espectros**.")

# ================= UTILIDADES EXTRAS =================

@bot.command(name="sugestao", aliases=["sugerir"])
async def sugestao(ctx, *, texto: str):
    if len(texto) > 1500: return await responder(ctx, "Sua sugestão deve ter no máximo 1500 caracteres.")
    e = criar_embed("💡 Nova sugestão", texto)
    e.add_field(name="Enviada por", value=ctx.author.mention)
    msg = await ctx.send(embed=e)
    for emoji in ("👍", "👎"):
        try: await msg.add_reaction(emoji)
        except discord.HTTPException: pass
    await responder(ctx, "✅ Sugestão publicada!")

@bot.command(name="convite", aliases=["invite"])
@commands.bot_has_permissions(create_instant_invite=True)
async def convite(ctx):
    link = await ctx.channel.create_invite(max_age=86400, max_uses=0, reason=f"Solicitado por {ctx.author}")
    await responder(ctx, f"🔗 Convite válido por 24 horas: {link.url}")

@bot.command(name="banner")
async def banner(ctx):
    if not ctx.guild.banner: return await responder(ctx, "Este servidor ainda não possui um banner.")
    e = criar_embed(f"🖼️ Banner — {ctx.guild.name}")
    e.set_image(url=ctx.guild.banner.url)
    await responder(ctx, embed=e)

@bot.command(name="dizer", aliases=["say"])
@commands.has_permissions(manage_messages=True)
async def dizer(ctx, *, texto: str):
    if len(texto) > 1900: return await responder(ctx, "A mensagem deve ter no máximo 1900 caracteres.")
    await ctx.send(texto, allowed_mentions=discord.AllowedMentions.none())
    try: await ctx.message.delete()
    except discord.HTTPException: pass


# ================= COMANDOS SLASH (/) =================
# Os comandos por menção continuam funcionando. Estes comandos são equivalentes
# interativos registrados no Discord e usam as mesmas bases JSON/economia.

async def slash_permitido(interaction: discord.Interaction, *, dono=False):
    if interaction.guild is None:
        await interaction.response.send_message("Use este comando dentro de um servidor.", ephemeral=True)
        return False
    if str(interaction.user.id) in blacklist_global and not eh_dono_id(interaction.user.id):
        await interaction.response.send_message("🚫 Você está na blacklist global.", ephemeral=True)
        return False
    if dono and not eh_dono_id(interaction.user.id):
        await interaction.response.send_message("🔒 Somente o dono global do SOMBRA AI pode usar isso.", ephemeral=True)
        return False
    if dono:
        return True
    restante = segundos_restantes()
    if restante is not None and restante <= 0:
        await interaction.response.send_message("⛔ O prazo global terminou. Os comandos estão bloqueados.", ephemeral=True)
        return False
    if not servidor_ativo(interaction.guild.id):
        await interaction.response.send_message("⏸️ O SOMBRA AI ainda não foi ativado neste servidor.", ephemeral=True)
        return False
    if manutencoes.get(str(interaction.guild.id), False) and not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("🛠️ Servidor em manutenção.", ephemeral=True)
        return False
    return True

async def slash_responder(interaction, texto=None, embed=None, *, ephemeral=False):
    kwargs = {"content": texto, "embed": embed, "ephemeral": ephemeral,
              "allowed_mentions": discord.AllowedMentions.none()}
    if interaction.response.is_done():
        await interaction.followup.send(**kwargs)
    else:
        await interaction.response.send_message(**kwargs)

class SlashContext:
    """Adaptador para reutilizar a partida Mines existente em interações Slash."""
    def __init__(self, interaction):
        self.interaction = interaction
        self.guild = interaction.guild
        self.author = interaction.user
        self.channel = interaction.channel
    async def reply(self, content=None, embed=None, **kwargs):
        await slash_responder(self.interaction, content, embed)
    async def send(self, content=None, embed=None, view=None, **kwargs):
        if self.interaction.response.is_done():
            return await self.interaction.followup.send(content=content, embed=embed, view=view, wait=True,
                allowed_mentions=discord.AllowedMentions.none())
        return await self.interaction.response.send_message(content=content, embed=embed, view=view, wait=True,
            allowed_mentions=discord.AllowedMentions.none())

@bot.tree.command(name="ajuda", description="Mostra as categorias de comandos do SOMBRA AI")
async def slash_ajuda(interaction: discord.Interaction):
    e = criar_embed("📚 SOMBRA AI • COMANDOS SLASH", "Use os comandos abaixo pelo menu `/` do Discord. Os comandos por menção `@SOMBRA AI` continuam disponíveis.")
    e.add_field(name="Painéis", value="`/economia` `/diversao` `/moderacao` `/membro` `/comunidade` `/dono`", inline=False)
    e.add_field(name="Diversão e jogos", value="`/jogos trivia` `/jogos quiz` `/jogos adivinhar` `/jogos forca` `/jogos rpg` `/jogos batalha` `/jogos memoria` `/jogos desafio` `/dado` `/moeda` `/piada`", inline=False)
    e.add_field(name="Economia e perfil", value="`/itens inventario` `/itens loja` `/itens comprar` `/itens vender` `/itens missao` `/itens conquistas` `/itens recompensa` `/itens caca` `/itens pescaria` `/comunidade-extra nivel` `/comunidade-extra xp` `/comunidade-extra leaderboard`", inline=False)
    e.add_field(name="Comunidade", value="`/social casamento` `/social amizade` `/social reputacao` `/social apresentar` `/social lembrete` `/comunidade-extra aniversario` `/comunidade-extra meta` `/comunidade-extra boasvindas` `/comunidade-extra despedida`", inline=False)
    e.add_field(name="Administração", value="`/gestao backup` `/gestao estatisticas` `/gestao diagnostico` `/gestao mensagemglobal` `/gestao manutencaoglobal` `/blacklist ativar` `/blacklist desativar` `/add-bot`", inline=False)
    e.add_field(name="Principais", value="`/saldo` `/diario` `/trabalhar` `/mines` `/dice` `/sorteio` `/drop` `/banir` `/expulsar`", inline=False)
    await slash_responder(interaction, embed=e, ephemeral=True)

@bot.tree.command(name="ativar", description="Ativa o SOMBRA AI neste servidor (somente o dono do bot)")
async def slash_ativar(interaction: discord.Interaction):
    if not await slash_permitido(interaction, dono=True): return
    ativos[str(interaction.guild.id)] = True
    salvar(ARQ_ATIVOS, ativos)
    await slash_responder(interaction, "✅ SOMBRA AI ativado neste servidor.")

@bot.tree.command(name="desativar", description="Desativa o SOMBRA AI neste servidor (somente o dono do bot)")
async def slash_desativar(interaction: discord.Interaction):
    if not await slash_permitido(interaction, dono=True): return
    ativos[str(interaction.guild.id)] = False
    salvar(ARQ_ATIVOS, ativos)
    await slash_responder(interaction, "⏸️ SOMBRA AI desativado neste servidor.")

@bot.tree.command(name="time", description="Define o tempo global de funcionamento (somente o dono)")
@app_commands.describe(duracao="Ex.: 30m, 2h, 1d ou off para remover o limite")
async def slash_time(interaction: discord.Interaction, duracao: str):
    if not await slash_permitido(interaction, dono=True): return
    try: segundos = converter_tempo(duracao)
    except ValueError as erro: return await slash_responder(interaction, f"❌ {erro}", ephemeral=True)
    tempo_global["expira"] = None if segundos == 0 else agora().timestamp() + segundos
    salvar(ARQ_TEMPO, tempo_global)
    await slash_responder(interaction, "♾️ Limite removido." if segundos == 0 else f"⏱️ Prazo definido: **{tempo_texto(segundos)}**.")

@bot.tree.command(name="status", description="Mostra o status do bot neste servidor")
async def slash_status(interaction: discord.Interaction):
    restante = segundos_restantes()
    prazo = "Sem limite" if restante is None else ("Expirado" if restante == 0 else tempo_texto(restante))
    await slash_responder(interaction, embed=criar_embed("📊 Status do SOMBRA AI", f"Servidor: **{'ATIVO' if servidor_ativo(interaction.guild.id) else 'DESATIVADO'}**\nPrazo global: **{prazo}**"))

@bot.tree.command(name="ping", description="Mostra a latência do bot")
async def slash_ping(interaction: discord.Interaction):
    await slash_responder(interaction, embed=criar_embed("🏓 Pong!", f"Latência: **{round(bot.latency*1000)} ms**"))

async def painel_slash(interaction, titulo, descricao):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction, embed=criar_embed(titulo, descricao), ephemeral=True)

@bot.tree.command(name="economia", description="Abre o painel de economia e Espectros")
async def slash_economia(interaction: discord.Interaction):
    await painel_slash(interaction, "👻 PAINEL • ECONOMIA", "`/saldo` `/diario` `/trabalhar` `/transferir` `/apostar` `/dice` `/coinflip` `/roleta` `/double` `/slots` `/mines` `/crash` `/rankingespectros`")

@bot.tree.command(name="diversao", description="Abre o painel de diversão")
async def slash_diversao(interaction: discord.Interaction):
    await painel_slash(interaction, "🎉 PAINEL • DIVERSÃO", "`/dado` `/moeda` `/escolher` `/bola8` `/piada` `/ship` `/abraco` `/beijar` `/rate`")

@bot.tree.command(name="moderacao", description="Abre o painel de moderação")
async def slash_moderacao(interaction: discord.Interaction):
    await painel_slash(interaction, "🛡️ PAINEL • MODERAÇÃO", "`/banir` `/expulsar` `/timeout` `/limpar` `/lock` `/unlock` `/manutencao` `/antilink`")

@bot.tree.command(name="membro", description="Abre o painel de membros")
async def slash_membro(interaction: discord.Interaction):
    await painel_slash(interaction, "👥 PAINEL • MEMBROS", "`/userinfo` `/avatar` `/serverinfo` `/membrocount` `/saldo`")

@bot.tree.command(name="comunidade", description="Abre o painel de comunidade")
async def slash_comunidade(interaction: discord.Interaction):
    await painel_slash(interaction, "📢 PAINEL • COMUNIDADE", "`/divulgar` `/enquete` `/sorteio` `/drop` `/sugestao` `/convite`")

@bot.tree.command(name="dono", description="Mostra os comandos exclusivos do dono do bot")
async def slash_dono(interaction: discord.Interaction):
    if not await slash_permitido(interaction, dono=True): return
    await slash_responder(interaction, embed=criar_embed("👑 PAINEL • DONO", "`/ativar` `/desativar` `/time` `/addespectros` `/removerespectros`"), ephemeral=True)

@bot.tree.command(name="saldo", description="Consulta seu saldo ou o saldo de outro membro")
@app_commands.describe(membro="Membro cuja carteira deseja consultar")
async def slash_saldo(interaction: discord.Interaction, membro: discord.Member = None):
    if not await slash_permitido(interaction): return
    alvo = membro or interaction.user
    ctx = SlashContext(interaction)
    await slash_responder(interaction, embed=criar_embed("👻 Carteira de Espectros", f"{alvo.mention} possui **{saldo_espectros(ctx, alvo):,} Espectros**."))

@bot.tree.command(name="diario", description="Resgata sua recompensa diária aleatória")
async def slash_diario(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    ctx = SlashContext(interaction); chave = chave_economia(ctx); ts = agora().timestamp()
    falta = 86400 - (ts - float(economia["diarios"].get(chave, 0)))
    if falta > 0: return await slash_responder(interaction, f"⏳ Volte em **{tempo_texto(falta)}**.", ephemeral=True)
    premio = random.randint(1, 200); definir_saldo(ctx, ctx.author, saldo_espectros(ctx) + premio)
    economia["diarios"][chave] = ts; salvar(ARQ_ESPECTROS, economia)
    await slash_responder(interaction, embed=criar_embed("🎁 Recompensa diária", f"Você recebeu **{premio} Espectros**! Saldo: **{saldo_espectros(ctx):,}**."))

@bot.tree.command(name="trabalhar", description="Trabalha para ganhar Espectros")
async def slash_trabalhar(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    ctx=SlashContext(interaction); premio=random.randint(20,100); definir_saldo(ctx,ctx.author,saldo_espectros(ctx)+premio)
    await slash_responder(interaction, f"🧰 Você recebeu **{premio} Espectros**. Saldo: **{saldo_espectros(ctx):,}**.")

@bot.tree.command(name="transferir", description="Transfere Espectros para outro membro")
async def slash_transferir(interaction: discord.Interaction, membro: discord.Member, quantidade: app_commands.Range[int,1,1000000000]):
    if not await slash_permitido(interaction): return
    ctx=SlashContext(interaction)
    if membro.bot or membro.id == interaction.user.id: return await slash_responder(interaction,"Escolha outro membro que não seja bot.",ephemeral=True)
    if saldo_espectros(ctx)<quantidade: return await slash_responder(interaction,"❌ Saldo insuficiente.",ephemeral=True)
    definir_saldo(ctx,ctx.author,saldo_espectros(ctx)-quantidade); definir_saldo(ctx,membro,saldo_espectros(ctx,membro)+quantidade)
    await slash_responder(interaction,f"✅ Você transferiu **{quantidade:,} Espectros** para {membro.mention}.")

async def slash_jogo_aposta(interaction, quantidade, titulo, resultado, retorno):
    if not await slash_permitido(interaction): return
    ctx=SlashContext(interaction); ok,saldo=validar_aposta(ctx,quantidade)
    if not ok: return await slash_responder(interaction,saldo,ephemeral=True)
    await slash_responder(interaction,embed=criar_embed(titulo,f"{resultado}\nAposta: **{quantidade:,}**\nRetorno: **{retorno:,}**\nSaldo final: **{saldo-quantidade+retorno:,}** Espectros."))
    definir_saldo(ctx,ctx.author,saldo-quantidade+retorno)

@bot.tree.command(name="apostar", description="Faz uma aposta simples de Espectros")
async def slash_apostar(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000]):
    ganhou=random.random()<0.45; await slash_jogo_aposta(interaction,quantidade,"🎰 Aposta simples","🎉 Você ganhou!" if ganhou else "💀 Você perdeu.",quantidade*2 if ganhou else 0)

@bot.tree.command(name="dice", description="Aposta Espectros e tenta acertar um número de 1 a 6")
async def slash_dice(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000], numero: app_commands.Range[int,1,6]):
    r=random.randint(1,6); await slash_jogo_aposta(interaction,quantidade,"🎲 Dice",f"Número sorteado: **{r}**.",quantidade*5 if numero==r else 0)

@bot.tree.command(name="coinflip", description="Aposta em cara ou coroa")
@app_commands.choices(escolha=[app_commands.Choice(name="Cara",value="cara"),app_commands.Choice(name="Coroa",value="coroa")])
async def slash_coinflip(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000], escolha: app_commands.Choice[str]):
    r=random.choice(["cara","coroa"]); await slash_jogo_aposta(interaction,quantidade,"🪙 Coinflip",f"Resultado: **{r.upper()}**.",int(quantidade*1.9) if escolha.value==r else 0)

@bot.tree.command(name="roleta", description="Aposta na cor da roleta")
@app_commands.choices(escolha=[app_commands.Choice(name="Vermelho",value="vermelho"),app_commands.Choice(name="Preto",value="preto"),app_commands.Choice(name="Verde",value="verde")])
async def slash_roleta(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000], escolha: app_commands.Choice[str]):
    r=random.choices(["vermelho","preto","verde"],weights=[18,18,1])[0]; mult=14 if r=="verde" else 2
    await slash_jogo_aposta(interaction,quantidade,"🎡 Roleta",f"Resultado: **{r}**.",quantidade*mult if escolha.value==r else 0)

@bot.tree.command(name="double", description="Aposta no resultado do Double")
@app_commands.choices(escolha=[app_commands.Choice(name="Vermelho",value="vermelho"),app_commands.Choice(name="Preto",value="preto"),app_commands.Choice(name="Branco",value="branco")])
async def slash_double(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000], escolha: app_commands.Choice[str]):
    r=random.choices(["vermelho","preto","branco"],weights=[47,47,6])[0]; mult=14 if r=="branco" else 2
    await slash_jogo_aposta(interaction,quantidade,"🎯 Double",f"Resultado: **{r}**.",quantidade*mult if escolha.value==r else 0)

@bot.tree.command(name="slots", description="Joga no caça-níquel com Espectros")
async def slash_slots(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000]):
    simbolos=["🍒","🍋","🍇","⭐","7️⃣"]; rolos=[random.choice(simbolos) for _ in range(3)]
    iguais=len(set(rolos))==1; par=len(set(rolos))==2; retorno=int(quantidade*(8 if iguais else 1.5 if par else 0))
    await slash_jogo_aposta(interaction,quantidade,"🎰 Slots"," | ".join(rolos),retorno)

@bot.tree.command(name="mines", description="Inicia uma partida Mines interativa 5x5")
@app_commands.describe(bombas="Quantidade de bombas (1 a 20)", aposta="Aposta em Espectros")
async def slash_mines(interaction: discord.Interaction, bombas: app_commands.Range[int,1,20], aposta: app_commands.Range[int,1,1000000000]):
    if not await slash_permitido(interaction): return
    ctx=SlashContext(interaction); ok,saldo=validar_aposta(ctx,aposta)
    if not ok: return await slash_responder(interaction,saldo,ephemeral=True)
    chave=(ctx.guild.id,ctx.author.id)
    if chave in mines_ativos: return await slash_responder(interaction,"Você já tem uma partida ativa.",ephemeral=True)
    definir_saldo(ctx,ctx.author,saldo-aposta); jogo=MinesGame(ctx,bombas,aposta); mines_ativos[chave]=jogo
    jogo.board_message=await ctx.send(embed=jogo.embed(),view=jogo.board_view)
    jogo.cash_message=await interaction.followup.send(content=f"💰 Saque disponível: **{jogo.premio_atual:,} Espectros**.",view=jogo.cash_view,wait=True)

@bot.tree.command(name="dado", description="Rola um dado com a quantidade de lados escolhida")
async def slash_dado(interaction: discord.Interaction, lados: app_commands.Range[int,2,1000]=6):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,f"🎲 Resultado: **{random.randint(1,lados)}** (dado de {lados} lados).")

@bot.tree.command(name="moeda", description="Joga cara ou coroa")
async def slash_moeda(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,f"🪙 Resultado: **{random.choice(['CARA','COROA'])}**!")

@bot.tree.command(name="piada", description="Conta uma piada")
async def slash_piada(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,"😂 Por que o computador foi ao médico? Porque estava com vírus!")

@bot.tree.command(name="banir", description="Bane um membro do servidor")
@app_commands.default_permissions(ban_members=True)
async def slash_banir(interaction: discord.Interaction, membro: discord.Member, motivo: str="Não informado"):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.ban_members: return await slash_responder(interaction,"Sem permissão para banir.",ephemeral=True)
    if membro.id==interaction.guild.owner_id or membro.top_role>=interaction.user.top_role or (interaction.guild.me and membro.top_role>=interaction.guild.me.top_role):
        return await slash_responder(interaction,"A hierarquia de cargos impede essa ação.",ephemeral=True)
    await membro.ban(reason=f"{interaction.user}: {motivo}")
    await slash_responder(interaction,f"🔨 {membro} foi banido. Motivo: {motivo}")

@bot.tree.command(name="expulsar", description="Expulsa um membro do servidor")
@app_commands.default_permissions(kick_members=True)
async def slash_expulsar(interaction: discord.Interaction, membro: discord.Member, motivo: str="Não informado"):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.kick_members: return await slash_responder(interaction,"Sem permissão para expulsar.",ephemeral=True)
    if membro.id==interaction.guild.owner_id or membro.top_role>=interaction.user.top_role or (interaction.guild.me and membro.top_role>=interaction.guild.me.top_role):
        return await slash_responder(interaction,"A hierarquia de cargos impede essa ação.",ephemeral=True)
    await membro.kick(reason=f"{interaction.user}: {motivo}")
    await slash_responder(interaction,f"👢 {membro} foi expulso. Motivo: {motivo}")

@bot.tree.command(name="timeout", description="Aplica timeout em um membro por minutos")
@app_commands.default_permissions(moderate_members=True)
async def slash_timeout(interaction: discord.Interaction, membro: discord.Member, minutos: app_commands.Range[int,1,40320], motivo: str="Não informado"):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.moderate_members: return await slash_responder(interaction,"Sem permissão para timeout.",ephemeral=True)
    if membro.top_role>=interaction.user.top_role or (interaction.guild.me and membro.top_role>=interaction.guild.me.top_role): return await slash_responder(interaction,"A hierarquia de cargos impede essa ação.",ephemeral=True)
    await membro.timeout(timedelta(minutes=minutos),reason=f"{interaction.user}: {motivo}")
    await slash_responder(interaction,f"🔇 {membro.mention} recebeu timeout por **{minutos} minutos**.")

@bot.tree.command(name="limpar", description="Apaga mensagens recentes do canal")
@app_commands.default_permissions(manage_messages=True)
async def slash_limpar(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,100]):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_messages: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    apagadas=await interaction.channel.purge(limit=quantidade)
    await interaction.followup.send(f"🧹 {len(apagadas)} mensagens apagadas.",ephemeral=True)

@bot.tree.command(name="lock", description="Bloqueia o envio de mensagens no canal atual")
@app_commands.default_permissions(manage_channels=True)
async def slash_lock(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_channels: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    ow=interaction.channel.overwrites_for(interaction.guild.default_role); ow.send_messages=False
    await interaction.channel.set_permissions(interaction.guild.default_role,overwrite=ow,reason=f"Lock por {interaction.user}")
    await slash_responder(interaction,"🔒 Canal bloqueado.")

@bot.tree.command(name="unlock", description="Libera o envio de mensagens no canal atual")
@app_commands.default_permissions(manage_channels=True)
async def slash_unlock(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_channels: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    ow=interaction.channel.overwrites_for(interaction.guild.default_role); ow.send_messages=None
    await interaction.channel.set_permissions(interaction.guild.default_role,overwrite=ow,reason=f"Unlock por {interaction.user}")
    await slash_responder(interaction,"🔓 Canal desbloqueado.")

@bot.tree.command(name="serverinfo", description="Mostra informações do servidor")
async def slash_serverinfo(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    g=interaction.guild; e=criar_embed(f"📊 {g.name}",f"ID: `{g.id}`\nMembros: **{g.member_count}**\nCanais: **{len(g.channels)}**\nCriado em: <t:{int(g.created_at.timestamp())}:D>")
    if g.icon: e.set_thumbnail(url=g.icon.url)
    await slash_responder(interaction,embed=e)

@bot.tree.command(name="userinfo", description="Mostra informações de um membro")
async def slash_userinfo(interaction: discord.Interaction, membro: discord.Member=None):
    if not await slash_permitido(interaction): return
    m=membro or interaction.user; e=criar_embed(f"👤 {m}",f"Menção: {m.mention}\nID: `{m.id}`\nConta criada: <t:{int(m.created_at.timestamp())}:D>\nEntrou: <t:{int(m.joined_at.timestamp())}:D>" if m.joined_at else f"ID: `{m.id}`")
    e.set_thumbnail(url=m.display_avatar.url); await slash_responder(interaction,embed=e)

@bot.tree.command(name="avatar", description="Mostra o avatar de um membro")
async def slash_avatar(interaction: discord.Interaction, membro: discord.Member=None):
    if not await slash_permitido(interaction): return
    m=membro or interaction.user; e=criar_embed(f"🖼️ Avatar de {m}"); e.set_image(url=m.display_avatar.url); await slash_responder(interaction,embed=e)

@bot.tree.command(name="membrocount", description="Mostra a quantidade de membros")
async def slash_membrocount(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,f"👥 Este servidor possui **{interaction.guild.member_count} membros**.")

@bot.tree.command(name="divulgar", description="Publica uma divulgação em embed")
@app_commands.default_permissions(manage_messages=True)
async def slash_divulgar(interaction: discord.Interaction, texto: str):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_messages: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await interaction.channel.send(embed=criar_embed("📢 DIVULGAÇÃO",texto,discord.Color.gold()),allowed_mentions=discord.AllowedMentions.none())
    await slash_responder(interaction,"✅ Divulgação publicada.",ephemeral=True)

@bot.tree.command(name="sorteio", description="Cria um sorteio por reação")
@app_commands.default_permissions(manage_guild=True)
async def slash_sorteio(interaction: discord.Interaction, premio: str, duracao_segundos: app_commands.Range[int,10,604800]=60, vencedores: app_commands.Range[int,1,10]=1):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_guild: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    e=criar_embed("🎉 SORTEIO ABERTO!",f"**Prêmio:** {premio}\n**Duração:** {tempo_texto(duracao_segundos)}\n**Vencedores:** {vencedores}\n\nReaja com 🎉 para participar!")
    await interaction.response.send_message(embed=e); msg=await interaction.original_response(); await msg.add_reaction("🎉")
    async def finalizar():
        await asyncio.sleep(duracao_segundos)
        try:
            m=await interaction.channel.fetch_message(msg.id); reacao=discord.utils.get(m.reactions,emoji="🎉"); pessoas=[]
            if reacao:
                async for u in reacao.users():
                    if not u.bot: pessoas.append(u)
            if pessoas:
                escolhidos=random.sample(pessoas,min(vencedores,len(pessoas)))
                await interaction.channel.send(f"🏆 Sorteio encerrado! **{premio}** — {', '.join(x.mention for x in escolhidos)}")
            else: await interaction.channel.send(f"Sorteio de **{premio}** encerrado sem participantes.")
        except discord.HTTPException: log.exception("Falha ao finalizar sorteio Slash")
    asyncio.create_task(finalizar())

@bot.tree.command(name="drop", description="Cria um drop para o primeiro membro que reagir")
@app_commands.default_permissions(manage_messages=True)
async def slash_drop(interaction: discord.Interaction, premio: str="Prêmio surpresa"):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_messages: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await interaction.response.send_message(embed=criar_embed("🎁 DROP LIBERADO!",f"**Prêmio:** {premio}\nReaja com 🎁. A primeira pessoa elegível ganha!"))
    msg=await interaction.original_response(); drops_ativos[msg.id]={"guild":interaction.guild.id,"item":premio[:500],"ganho":False}; await msg.add_reaction("🎁")

@bot.tree.command(name="manutencao", description="Ativa, desativa ou consulta a manutenção do servidor")
@app_commands.choices(estado=[app_commands.Choice(name="Status",value="status"),app_commands.Choice(name="Ativar",value="on"),app_commands.Choice(name="Desativar",value="off")])
async def slash_manutencao(interaction: discord.Interaction, estado: app_commands.Choice[str]):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.administrator: return await slash_responder(interaction,"Somente administradores podem alterar a manutenção.",ephemeral=True)
    atual=manutencoes.get(str(interaction.guild.id),False)
    if estado.value!="status": manutencoes[str(interaction.guild.id)]=estado.value=="on"; salvar(ARQ_MANUTENCAO,manutencoes); atual=manutencoes[str(interaction.guild.id)]
    await slash_responder(interaction,"🛠️ Manutenção **ATIVA**." if atual else "✅ Manutenção **DESATIVADA**.")

@bot.tree.command(name="antilink", description="Ativa ou desativa o bloqueio de convites de outros servidores")
@app_commands.choices(estado=[app_commands.Choice(name="Status",value="status"),app_commands.Choice(name="Ativar",value="on"),app_commands.Choice(name="Desativar",value="off")])
async def slash_antilink(interaction: discord.Interaction, estado: app_commands.Choice[str]):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_guild: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    if estado.value!="status": antilink[str(interaction.guild.id)]=estado.value=="on"; salvar(ARQ_ANTILINK,antilink)
    await slash_responder(interaction,"🔗 Anti-link: **ATIVO**." if antilink.get(str(interaction.guild.id),False) else "🔗 Anti-link: **DESATIVADO**.")

@bot.tree.command(name="addespectros", description="Adiciona Espectros a um membro (somente dono do bot)")
async def slash_addespectros(interaction: discord.Interaction, membro: discord.Member, quantidade: app_commands.Range[int,1,1000000000]):
    if not await slash_permitido(interaction,dono=True): return
    ctx=SlashContext(interaction); novo=saldo_espectros(ctx,membro)+quantidade; definir_saldo(ctx,membro,novo)
    await slash_responder(interaction,f"👑 Adicionados **{quantidade:,} Espectros** para {membro.mention}. Saldo: **{novo:,}**.")

@bot.tree.command(name="removerespectros", description="Remove Espectros de um membro (somente dono do bot)")
async def slash_removerespectros(interaction: discord.Interaction, membro: discord.Member, quantidade: app_commands.Range[int,1,1000000000]):
    if not await slash_permitido(interaction,dono=True): return
    ctx=SlashContext(interaction); novo=max(0,saldo_espectros(ctx,membro)-quantidade); definir_saldo(ctx,membro,novo)
    await slash_responder(interaction,f"👑 Saldo de {membro.mention} atualizado para **{novo:,} Espectros**.")

@bot.tree.command(name="bola8", description="Responde sua pergunta com a bola 8")
async def slash_bola8(interaction: discord.Interaction, pergunta: str):
    if not await slash_permitido(interaction): return
    respostas=["Com certeza!","Acho que sim.","Não conte com isso.","Tente novamente mais tarde.","As chances são boas.","Minha resposta é não.","Tudo indica que sim."]
    await slash_responder(interaction,f"🎱 **Pergunta:** {pergunta[:700]}\n**Resposta:** {random.choice(respostas)}")

@bot.tree.command(name="escolher", description="Escolhe aleatoriamente entre duas opções")
async def slash_escolher(interaction: discord.Interaction, opcao1: str, opcao2: str):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,f"🤔 Eu escolho: **{random.choice([opcao1,opcao2])}**")

@bot.tree.command(name="sugestao", description="Publica uma sugestão para a comunidade")
async def slash_sugestao(interaction: discord.Interaction, texto: str):
    if not await slash_permitido(interaction): return
    e=criar_embed("💡 Nova sugestão",texto[:1500]); e.add_field(name="Enviada por",value=interaction.user.mention)
    await interaction.response.send_message(embed=e); msg=await interaction.original_response()
    for emoji in ("👍","👎"):
        try: await msg.add_reaction(emoji)
        except discord.HTTPException: pass

# Sincronização global feita no on_ready. Pode levar alguns minutos para o Discord
# mostrar os novos comandos; convide o bot com o escopo applications.commands.
# ================= FIM DOS COMANDOS SLASH =================



# ================= NOVOS COMANDOS (MENÇÃO + SLASH) =================
ARQ_EXTRA = "sombra_dados_extra.json"
ARQ_BLACKLIST = "sombra_blacklist.json"
extra = carregar(ARQ_EXTRA, {"xp": {}, "inventarios": {}, "casamentos": {}, "amizades": {}, "reputacao": {}, "lembretes": {}, "aniversarios": {}, "metas": {}, "boasvindas": {}, "despedida": {}, "contadores": {}})
blacklist_global = carregar(ARQ_BLACKLIST, [])
for k in ("xp", "inventarios", "casamentos", "amizades", "reputacao", "lembretes", "aniversarios", "metas", "boasvindas", "despedida", "contadores"):
    extra.setdefault(k, {})

def salvar_extra():
    salvar(ARQ_EXTRA, extra)

# Comandos realmente novos; os que já existiam no arquivo anterior não são duplicados.
NOVOS = {
 "trivia":"Pergunta de conhecimentos gerais", "adivinhar":"Desafio de adivinhar número", "forca":"Jogo da forca simples", "rpg":"Ficha de aventura RPG", "batalha":"Duelo divertido entre membros", "quiz":"Pergunta rápida de quiz", "completar":"Complete uma frase", "memoria":"Desafio de memória", "personalidade":"Resultado divertido de personalidade", "desafio":"Receba um desafio aleatório",
 "inventario":"Mostra seus itens", "loja":"Mostra a loja virtual", "comprar":"Compra item da loja", "vender":"Vende item do inventário", "missao":"Recebe uma missão", "missoes":"Mostra suas missões", "conquistas":"Mostra conquistas", "recompensa":"Resgata uma recompensa por objetivo", "cofre":"Guarda Espectros no cofre", "assaltar":"Tentativa de roubo fictício com risco", "caca":"Caça recompensas virtuais", "pescaria":"Pesca itens virtuais",
 "casamento":"Pedido de casamento virtual", "divorcio":"Encerra casamento virtual", "amizade":"Registra amizade virtual", "amizadeinfo":"Mostra suas amizades", "reputacao":"Mostra sua reputação", "dareputacao":"Dá reputação a um membro", "apresentar":"Cria sua apresentação", "sugestaopessoal":"Envia sugestão para a equipe", "lembrete":"Registra um lembrete",
 "topmensagens":"Ranking de mensagens (dados coletados após ativação)", "topvoz":"Ranking de tempo em voz (quando disponível)", "nivel":"Mostra seu nível", "xp":"Mostra sua experiência", "leaderboard":"Ranking de XP", "meta":"Define ou consulta meta da comunidade", "contador":"Configura ou consulta contador", "boasvindas":"Configura mensagem de boas-vindas", "despedida":"Configura mensagem de despedida", "aniversario":"Registra seu aniversário",
 "backup":"Gera resumo de backup dos dados", "restaurar":"Instruções de restauração do backup", "estatisticas":"Estatísticas do bot", "usuariosglobal":"Total de usuários em servidores acessíveis", "manutencaoglobal":"Ativa/desativa manutenção global (dono)", "mensagemglobal":"Envia comunicado global (dono)", "reiniciar":"Solicita reinício controlado (dono)", "whitelist":"Remove usuário da blacklist global (dono)", "diagnostico":"Verifica estado básico do bot"
}

async def executar_novo(ctx, nome, argumento=""):
    uid = str(ctx.author.id); gid = str(ctx.guild.id) if ctx.guild else "dm"
    texto = (argumento or "").strip()
    if nome == "trivia" or nome == "quiz":
        q, a = random.choice([( "Qual é o maior planeta do Sistema Solar?", "Júpiter"),("Quantos lados tem um hexágono?","6"),("Qual é a capital do Japão?","Tóquio"),("Qual gás as plantas absorvem?","Gás carbônico")])
        return f"🧠 **{q}**\nResponda no chat! Resposta: ||{a}||"
    if nome == "adivinhar":
        n=random.randint(1,20); return f"🔢 Pensei em um número de 1 a 20. Seu desafio é descobrir! (Rodada demonstrativa: ||{n}||)"
    if nome == "forca":
        palavra=random.choice(["discord","sombra","espectros","aventura","python"]); return f"🎯 **Forca:** palavra com **{len(palavra)} letras**: `{ ' '.join('_' for _ in palavra) }` — tema: tecnologia/jogos."
    if nome == "rpg":
        return f"🧙 **Ficha RPG de {ctx.author.display_name}**\nClasse: **{random.choice(['Guerreiro','Mago','Arqueiro','Ladino'])}** | Nível: **1** | Vida: **{random.randint(80,120)}** | Poder: **{random.randint(10,30)}**"
    if nome == "batalha":
        return f"⚔️ {ctx.author.mention} iniciou um duelo amistoso! Use `/batalha` ou mencione um adversário no comando. Resultado fictício: **{random.choice(['vitória épica','empate','derrota honrosa'])}**."
    if nome == "completar":
        return "✍️ Complete: **'A melhor aventura começa quando...'**"
    if nome == "memoria":
        seq=' '.join(random.choices(['🍎','🚀','🐱','⭐','🎮','🌙'],k=5)); return f"🧠 Memorize esta sequência: **{seq}** (ela ficará visível por alguns segundos no chat)."
    if nome == "personalidade":
        return f"🔮 Seu perfil divertido: **{random.choice(['Explorador','Líder','Estrategista','Criativo','Misterioso'])}**."
    if nome == "desafio":
        return "🎯 Seu desafio: " + random.choice(["elogie três pessoas do servidor.","conte uma curiosidade interessante.","mande uma mensagem positiva.","resolva uma charada."])
    if nome == "inventario":
        inv=extra['inventarios'].get(f'{gid}:{uid}',[]); return "🎒 **Seu inventário:** " + (', '.join(inv) if inv else "vazio. Visite `/loja`.")
    if nome == "loja":
        return "🛒 **Loja SOMBRA**\n`poção` — 50 Espectros\n`amulet o` — 100 Espectros\n`espada` — 250 Espectros\nCompre com `/comprar item` (itens cosméticos/virtuais)."
    if nome == "comprar":
        item=texto.lower().replace(' ', '')
        precos={'pocao':50,'poção':50,'amuleto':100,'espada':250}
        if item not in precos: return "Item inválido. Consulte `/loja`: poção, amuleto ou espada."
        saldo=saldo_espectros(ctx)
        if saldo<precos[item]: return f"Você precisa de {precos[item]} Espectros. Saldo: {saldo}."
        definir_saldo(ctx,ctx.author,saldo-precos[item]); chave=f'{gid}:{uid}'; extra['inventarios'].setdefault(chave,[]).append(item); salvar_extra()
        return f"✅ Você comprou **{item}** por {precos[item]} Espectros."
    if nome == "vender":
        chave=f'{gid}:{uid}'; inv=extra['inventarios'].setdefault(chave,[]); item=texto.lower().replace(' ','')
        if item not in inv: return "Você não possui esse item no inventário."
        inv.remove(item); valor={'pocao':25,'poção':25,'amuleto':50,'espada':125}.get(item,10); definir_saldo(ctx,ctx.author,saldo_espectros(ctx)+valor); salvar_extra(); return f"💰 Item vendido por {valor} Espectros."
    if nome in ('missao','missoes'):
        return "📜 **Missões disponíveis**\n1. Converse no servidor: recompensa 30 Espectros.\n2. Ajude um membro: recompensa 50 Espectros.\n3. Participe de um evento: recompensa 75 Espectros."
    if nome == "conquistas":
        return f"🏅 Conquistas de {ctx.author.mention}: **Novato** (perfil criado). Mais conquistas serão liberadas conforme os recursos forem usados."
    if nome == "recompensa":
        chave=f'{gid}:{uid}'; ultima=extra.setdefault('recompensas',{}).get(chave,0); agora_ts=agora().timestamp()
        if agora_ts-ultima<86400: return f"⏳ Próxima recompensa em {tempo_texto(86400-(agora_ts-ultima))}."
        premio=random.randint(20,80); definir_saldo(ctx,ctx.author,saldo_espectros(ctx)+premio); extra['recompensas'][chave]=agora_ts; salvar_extra(); return f"🎁 Você recebeu **{premio} Espectros**!"
    if nome == "cofre":
        return f"🏦 Cofre virtual: seu saldo atual é **{saldo_espectros(ctx):,} Espectros**. A função de depósito/saque será liberada em uma próxima atualização."
    if nome == "assaltar":
        alvo=re.search(r'<@!?(\d+)>',texto)
        if not alvo: return "Mencione um membro: `/assaltar @membro`."
        if int(alvo.group(1))==ctx.author.id: return "Você não pode assaltar a si mesmo."
        saldo=saldo_espectros(ctx); custo=min(saldo,random.randint(5,30))
        if random.random()<0.45: premio=random.randint(10,50); definir_saldo(ctx,ctx.author,saldo+premio); return f"🕵️ Você conseguiu a missão fictícia e ganhou {premio} Espectros!"
        definir_saldo(ctx,ctx.author,saldo-custo); return f"🚨 Você foi pego! Perdeu {custo} Espectros."
    if nome in ('caca','pescaria'):
        premio=random.randint(10,60); definir_saldo(ctx,ctx.author,saldo_espectros(ctx)+premio); return f"{'🏹 Caçada' if nome=='caca' else '🎣 Pescaria'} concluída! Você encontrou **{premio} Espectros**."
    if nome in ('casamento','amizade'):
        m=re.search(r'<@!?(\d+)>',texto)
        if not m: return f"Mencione alguém: `/{nome} @membro`."
        alvo=m.group(1)
        if alvo==uid: return "Você não pode escolher a si mesmo."
        tabela='casamentos' if nome=='casamento' else 'amizades'; extra[tabela].setdefault(f'{gid}:{uid}',[]).append(alvo); salvar_extra()
        return f"💜 Pedido/registro enviado para <@{alvo}>! (Sistema social virtual; depende da confirmação da outra pessoa.)"
    if nome == "divorcio":
        extra['casamentos'].pop(f'{gid}:{uid}',None); salvar_extra(); return "💔 Registro de casamento removido."
    if nome == "amizadeinfo":
        lista=extra['amizades'].get(f'{gid}:{uid}',[]); return "🤝 Amizades registradas: " + (', '.join(f'<@{x}>' for x in lista) if lista else "nenhuma.")
    if nome == "reputacao":
        return f"⭐ Sua reputação: **{extra['reputacao'].get(f'{gid}:{uid}',0)} pontos**."
    if nome == "dareputacao":
        m=re.search(r'<@!?(\d+)>',texto)
        if not m: return "Mencione o membro para dar reputação."
        alvo=m.group(1); k=f'{gid}:{alvo}'; extra['reputacao'][k]=extra['reputacao'].get(k,0)+1; salvar_extra(); return f"⭐ Você deu reputação para <@{alvo}>."
    if nome == "apresentar":
        return f"👋 **Apresentação de {ctx.author.display_name}**\n{texto or 'Ainda não escreveu uma apresentação. Use `/apresentar seu texto`.'}"
    if nome == "sugestaopessoal":
        return "💡 Sugestão recebida: " + (texto[:800] or "Envie o texto da sugestão.")
    if nome == "lembrete":
        if not texto: return "Informe o lembrete: `/lembrete estudar às 18h`."
        extra['lembretes'].setdefault(f'{gid}:{uid}',[]).append(texto[:300]); salvar_extra(); return "📝 Lembrete salvo: **"+texto[:300]+"** (o bot não envia notificação automática ainda)."
    if nome == "perfil":
        xp=int(extra['xp'].get(f'{gid}:{uid}',0)); return f"👤 **Perfil de {ctx.author.display_name}**\nNível: {xp//100+1} | XP: {xp} | Espectros: {saldo_espectros(ctx)} | Reputação: {extra['reputacao'].get(f'{gid}:{uid}',0)}"
    if nome in ('nivel','xp'):
        xp=int(extra['xp'].get(f'{gid}:{uid}',0)); return f"✨ {ctx.author.mention}: **{xp} XP**, nível **{xp//100+1}**."
    if nome == "leaderboard":
        linhas=sorted(((v,k) for k,v in extra['xp'].items() if k.startswith(gid+':')),reverse=True)[:10]; return "🏆 **Ranking XP**\n"+'\n'.join(f"{i}. <@{k.split(':')[1]}> — {v} XP" for i,(v,k) in enumerate(linhas,1)) if linhas else "Ainda não há XP registrado."
    if nome == "meta":
        extra['metas'][gid]=texto or extra['metas'].get(gid,'Nenhuma meta definida'); salvar_extra(); return "🎯 Meta da comunidade: **"+extra['metas'][gid]+"**"
    if nome == "contador":
        return f"🔢 Membros atuais: **{ctx.guild.member_count if ctx.guild else 0}**. (Contador automático por canal precisa de configuração de canal.)"
    if nome in ('boasvindas','despedida'):
        extra[nome][gid]=texto or extra[nome].get(gid,''); salvar_extra(); return f"✅ Mensagem de {nome} configurada: **{extra[nome][gid] or 'padrão'}**"
    if nome == "aniversario":
        if not re.fullmatch(r'\d{2}/\d{2}',texto): return "Informe no formato `DD/MM`, por exemplo `/aniversario 25/12`."
        extra['aniversarios'][f'{gid}:{uid}']=texto; salvar_extra(); return f"🎂 Aniversário registrado: **{texto}**."
    if nome == "topmensagens":
        linhas=sorted(((int(v),k) for k,v in extra["xp"].items() if k.startswith(gid+":")),reverse=True)[:10]
        return "📊 **Ranking de atividade (XP por mensagens)**\n"+"\n".join(f"{i}. <@{k.split(':')[1]}> — {v} mensagens/XP" for i,(v,k) in enumerate(linhas,1)) if linhas else "Ainda não há mensagens contabilizadas. A contagem começa após esta atualização."
    if nome == "topvoz": return "🎙️ Ranking de voz: requer rastreamento de entradas/saídas em canais de voz; ainda não há histórico acumulado."
    if nome == "backup":
        if not eh_dono_id(ctx.author.id): return "🔒 Somente o dono do bot pode criar backups."
        pacote={"ativos":ativos,"tempo":tempo_global,"avisos":avisos,"manutencoes":manutencoes,"antilink":antilink,"economia":economia,"extra":extra,"blacklist":blacklist_global}
        with open("sombra_backup.json","w",encoding="utf-8") as f: json.dump(pacote,f,ensure_ascii=False,indent=2)
        return f"💾 Backup criado em `sombra_backup.json` na pasta do bot. Inclui {len(ativos)} servidores, {len(economia['saldos'])} carteiras e {len(extra['xp'])} perfis XP."
    if nome == "restaurar":
        if not eh_dono_id(ctx.author.id): return "🔒 Somente o dono do bot pode restaurar backups."
        try:
            with open("sombra_backup.json","r",encoding="utf-8") as f: pacote=json.load(f)
            for alvo,chave in ((ativos,"ativos"),(tempo_global,"tempo"),(avisos,"avisos"),(manutencoes,"manutencoes"),(antilink,"antilink"),(economia,"economia"),(extra,"extra")):
                alvo.clear(); alvo.update(pacote.get(chave,{}))
            blacklist_global[:]=pacote.get("blacklist",[])
            salvar(ARQ_ATIVOS,ativos); salvar(ARQ_TEMPO,tempo_global); salvar(ARQ_AVISOS,avisos); salvar(ARQ_MANUTENCAO,manutencoes); salvar(ARQ_ANTILINK,antilink); salvar(ARQ_ESPECTROS,economia); salvar(ARQ_EXTRA,extra); salvar(ARQ_BLACKLIST,blacklist_global)
            return "♻️ Backup restaurado com sucesso."
        except (OSError,json.JSONDecodeError,TypeError): return "❌ Não encontrei um `sombra_backup.json` válido nesta pasta."
    if nome == "estatisticas": return f"📈 Servidores: {len(bot.guilds)} | Comandos prefixo: {len(bot.commands)} | Slash: {len(bot.tree.get_commands())} | Usuários em cache: {sum(g.member_count or 0 for g in bot.guilds)}"
    if nome == "usuariosglobal": return f"👥 Aproximadamente **{sum(g.member_count or 0 for g in bot.guilds)}** membros somados nos servidores acessíveis."
    if nome == "diagnostico": return f"🩺 Gateway: conectado | Latência: {round(bot.latency*1000)} ms | JSON: carregados | Servidores: {len(bot.guilds)}"
    if nome == "mensagemglobal":
        if not eh_dono_id(ctx.author.id): return "🔒 Somente o dono do bot pode usar este comando."
        if not texto: return "Informe o comunicado."
        enviados=0
        for g in bot.guilds:
            canal=discord.utils.get(g.text_channels, name='geral') or next((c for c in g.text_channels if c.permissions_for(g.me).send_messages),None)
            if canal:
                try: await canal.send(embed=criar_embed('📢 Comunicado SOMBRA AI',texto)); enviados+=1
                except discord.HTTPException: pass
        return f"📢 Comunicado enviado em {enviados} servidor(es)."
    if nome == "manutencaoglobal":
        if not eh_dono_id(ctx.author.id): return "🔒 Somente o dono do bot pode usar este comando."
        estado=texto.lower() in ('on','ativar','ligar','true');
        for g in bot.guilds: manutencoes[str(g.id)]=estado
        salvar(ARQ_MANUTENCAO,manutencoes); return "🛠️ Manutenção global **ATIVADA**." if estado else "✅ Manutenção global **DESATIVADA**."
    if nome == "whitelist":
        if not eh_dono_id(ctx.author.id): return "🔒 Somente o dono do bot pode usar este comando."
        m=re.search(r"<@!?(\d+)>|\b(\d{15,22})\b",texto)
        if not m: return "Informe uma menção ou ID: `@bot whitelist @membro`."
        alvo=m.group(1) or m.group(2); blacklist_global[:]=[x for x in blacklist_global if x!=alvo]; salvar(ARQ_BLACKLIST,blacklist_global); return f"✅ Usuário `{alvo}` removido da blacklist global."
    if nome == "reiniciar":
        if not eh_dono_id(ctx.author.id): return "🔒 Somente o dono do bot pode usar este comando."
        return "♻️ Para reiniciar com segurança no Termux, use `CTRL+C` e execute `python bot.py` novamente."
    if nome == "restaurar": return "Use os arquivos JSON de backup após parar o bot."
    return "Comando adicionado. Consulte `/ajuda` para ver as categorias."

@bot.listen("on_member_join")
async def enviar_boasvindas(membro):
    mensagem=extra.get("boasvindas",{}).get(str(membro.guild.id))
    canal=membro.guild.system_channel or discord.utils.get(membro.guild.text_channels,name="geral")
    if mensagem and canal:
        try: await canal.send(mensagem.replace("{user}",membro.mention).replace("{server}",membro.guild.name),allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException: pass

@bot.listen("on_member_remove")
async def enviar_despedida(membro):
    mensagem=extra.get("despedida",{}).get(str(membro.guild.id))
    canal=membro.guild.system_channel or discord.utils.get(membro.guild.text_channels,name="geral")
    if mensagem and canal:
        try: await canal.send(mensagem.replace("{user}",membro.display_name).replace("{server}",membro.guild.name),allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException: pass

# XP básico por mensagem; não conta bots nem mensagens sem texto.
@bot.listen("on_message")
async def registrar_xp(message):
    if message.author.bot or not message.guild or len(message.content.strip()) < 2: return
    chave=f'{message.guild.id}:{message.author.id}'
    extra['xp'][chave]=int(extra['xp'].get(chave,0))+1
    if extra['xp'][chave] % 10 == 0: salvar_extra()

# Blacklist é global e só o ID configurado em DISCORD_OWNER_ID pode alterar.
@bot.command(name="blacklist")
async def blacklist_prefix(ctx, acao: str="", membro: discord.User=None):
    if not eh_dono_id(ctx.author.id): return await responder(ctx,"🔒 Somente o dono global do bot pode ativar/desativar a blacklist.")
    acao=acao.lower(); uid=str(membro.id) if membro else None
    if acao in ('ativar','add','on') and uid:
        if uid not in blacklist_global: blacklist_global.append(uid)
        salvar(ARQ_BLACKLIST,blacklist_global); return await responder(ctx,f"🚫 {membro.mention} entrou na blacklist global.")
    if acao in ('desativar','remover','off') and uid:
        blacklist_global[:]=[x for x in blacklist_global if x!=uid]; salvar(ARQ_BLACKLIST,blacklist_global); return await responder(ctx,f"✅ {membro.mention} removido da blacklist global.")
    await responder(ctx,"Use: `@SOMBRA AI blacklist ativar @membro` ou `@SOMBRA AI blacklist desativar @membro`.")

@bot.command(name="add")
async def add_bot_prefix(ctx, palavra: str=""):
    if palavra.lower()!="bot": return await responder(ctx,"Use `@SOMBRA AI add bot` para gerar o convite.")
    if not bot.user: return await responder(ctx,"Bot ainda está iniciando.")
    perms=discord.Permissions(view_channel=True,send_messages=True,embed_links=True,attach_files=True,add_reactions=True,read_message_history=True,manage_messages=True,manage_channels=True,manage_roles=True,manage_guild=True,ban_members=True,kick_members=True,moderate_members=True,create_instant_invite=True)
    url=discord.utils.oauth_url(bot.user.id,permissions=perms,scopes=('bot','applications.commands'))
    await responder(ctx,f"🔗 **Adicionar o SOMBRA AI ao servidor:**\n{url}\n\nRevise as permissões antes de autorizar.")

# Registra os comandos por menção sem duplicar os comandos que já existiam.
for _nome in NOVOS:
    async def _callback(ctx, *, argumento="", nome=_nome):
        if not await verificacao_global(ctx): return
        resposta=await executar_novo(ctx,nome,argumento)
        await responder(ctx,resposta)
    bot.add_command(commands.Command(_callback,name=_nome,help=NOVOS[_nome]))

# Comandos Slash equivalentes para cada funcionalidade nova.
async def _slash_novo(interaction: discord.Interaction, argumento: str="", nome: str=""):
    if nome in ('manutencaoglobal','mensagemglobal','reiniciar','whitelist','backup','restaurar'):
        if not eh_dono_id(interaction.user.id): return await slash_responder(interaction,"🔒 Somente o dono global pode usar este comando.",ephemeral=True)
    elif not await slash_permitido(interaction): return
    ctx=SlashContext(interaction)
    resposta=await executar_novo(ctx,nome,argumento)
    await slash_responder(interaction,resposta)

def criar_callback_slash(nome):
    async def callback(interaction: discord.Interaction, argumento: str=""):
        await _slash_novo(interaction, argumento, nome)
    return callback

# Os comandos novos ficam agrupados por categoria para respeitar o limite
# de comandos globais do Discord. Ex.: /jogos trivia, /social casamento.
GRUPOS_NOVOS = {
    "jogos": app_commands.Group(name="jogos", description="Jogos e desafios"),
    "itens": app_commands.Group(name="itens", description="Inventário, loja e missões"),
    "social": app_commands.Group(name="social", description="Relacionamentos e perfil social"),
    "comunidade-extra": app_commands.Group(name="comunidade-extra", description="Níveis e ferramentas da comunidade"),
    "gestao": app_commands.Group(name="gestao", description="Ferramentas avançadas de administração"),
}
CATEGORIA_NOVO = {}
for nome in ("trivia","adivinhar","forca","rpg","batalha","quiz","completar","memoria","personalidade","desafio"):
    CATEGORIA_NOVO[nome]="jogos"
for nome in ("inventario","loja","comprar","vender","missao","missoes","conquistas","recompensa","cofre","assaltar","caca","pescaria"):
    CATEGORIA_NOVO[nome]="itens"
for nome in ("casamento","divorcio","amizade","amizadeinfo","reputacao","dareputacao","apresentar","sugestaopessoal","lembrete"):
    CATEGORIA_NOVO[nome]="social"
for nome in ("topmensagens","topvoz","nivel","xp","leaderboard","meta","contador","boasvindas","despedida","aniversario"):
    CATEGORIA_NOVO[nome]="comunidade-extra"
for nome in ("backup","restaurar","estatisticas","usuariosglobal","manutencaoglobal","mensagemglobal","reiniciar","whitelist","diagnostico"):
    CATEGORIA_NOVO[nome]="gestao"

for _nome,_desc in NOVOS.items():
    _cmd=app_commands.Command(name=_nome,description=_desc[:100],callback=criar_callback_slash(_nome))
    GRUPOS_NOVOS[CATEGORIA_NOVO[_nome]].add_command(_cmd)
for _grupo in GRUPOS_NOVOS.values():
    bot.tree.add_command(_grupo)

@bot.tree.command(name="perfil", description="Mostra seu perfil de comunidade")
async def slash_perfil(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    ctx=SlashContext(interaction); xp=int(extra['xp'].get(f'{interaction.guild.id}:{interaction.user.id}',0))
    await slash_responder(interaction, f"👤 **Perfil de {interaction.user.display_name}**\nNível: **{xp//100+1}** | XP: **{xp}** | Espectros: **{saldo_espectros(ctx)}** | Reputação: **{extra['reputacao'].get(f'{interaction.guild.id}:{interaction.user.id}',0)}**")

@bot.tree.command(name="add-bot",description="Gera o link para adicionar o SOMBRA AI a um servidor")
async def slash_add_bot(interaction: discord.Interaction):
    if not bot.user: return await slash_responder(interaction,"Bot ainda está iniciando.",ephemeral=True)
    url=discord.utils.oauth_url(bot.user.id,permissions=discord.Permissions(view_channel=True,send_messages=True,embed_links=True,attach_files=True,add_reactions=True,read_message_history=True,manage_messages=True,manage_channels=True,manage_roles=True,manage_guild=True,ban_members=True,kick_members=True,moderate_members=True,create_instant_invite=True),scopes=('bot','applications.commands'))
    await slash_responder(interaction,f"🔗 **Adicionar o SOMBRA AI:**\n{url}\n\nRevise as permissões antes de autorizar.",ephemeral=True)

blacklist_slash = app_commands.Group(name="blacklist", description="Gerenciamento da blacklist global (somente dono)")

@blacklist_slash.command(name="ativar", description="Adiciona um usuário à blacklist global")
async def slash_blacklist_ativar(interaction: discord.Interaction, membro: discord.User):
    if not await slash_permitido(interaction,dono=True): return
    if str(membro.id) not in blacklist_global: blacklist_global.append(str(membro.id))
    salvar(ARQ_BLACKLIST,blacklist_global)
    await slash_responder(interaction,f"🚫 {membro.mention} entrou na blacklist global.",ephemeral=True)

@blacklist_slash.command(name="desativar", description="Remove um usuário da blacklist global")
async def slash_blacklist_desativar(interaction: discord.Interaction, membro: discord.User):
    if not await slash_permitido(interaction,dono=True): return
    blacklist_global[:]=[x for x in blacklist_global if x!=str(membro.id)]
    salvar(ARQ_BLACKLIST,blacklist_global)
    await slash_responder(interaction,f"✅ {membro.mention} removido da blacklist global.",ephemeral=True)

bot.tree.add_command(blacklist_slash)



# ================= SLASH DOS COMANDOS ANTIGOS QUE FALTAVAM =================
@bot.tree.command(name="ship", description="Calcula compatibilidade divertida entre duas pessoas")
async def slash_ship(interaction: discord.Interaction, pessoa1: discord.Member, pessoa2: discord.Member):
    if not await slash_permitido(interaction): return
    pct=random.randint(0,100); barra="❤️"*(pct//10)+"🖤"*(10-pct//10)
    await slash_responder(interaction,embed=criar_embed("💘 Compatibilidade",f"{pessoa1.mention} + {pessoa2.mention}\n{barra}\n**{pct}%** (brincadeira!)"))

@bot.tree.command(name="abraco", description="Envia um abraço virtual")
async def slash_abraco(interaction: discord.Interaction, membro: discord.Member):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,f"🫂 {interaction.user.mention} mandou um abraço para {membro.mention}!")

@bot.tree.command(name="beijar", description="Envia um beijo virtual")
async def slash_beijar(interaction: discord.Interaction, membro: discord.Member):
    if not await slash_permitido(interaction): return
    await slash_responder(interaction,f"😘 {interaction.user.mention} mandou um beijo virtual para {membro.mention}!")

@bot.tree.command(name="rate", description="Dá uma nota divertida a um membro")
async def slash_rate(interaction: discord.Interaction, membro: discord.Member=None):
    if not await slash_permitido(interaction): return
    membro=membro or interaction.user
    await slash_responder(interaction,f"⭐ Avaliação brincalhona de {membro.mention}: **{random.randint(0,10)}/10**!")

@bot.tree.command(name="rankingespectros", description="Mostra o ranking de Espectros do servidor")
async def slash_rankingespectros(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    prefixo=f"{interaction.guild.id}:"; dados=[]
    for chave,valor in economia["saldos"].items():
        if chave.startswith(prefixo):
            try: dados.append((int(valor),int(chave.split(":",1)[1])))
            except (ValueError,TypeError): pass
    dados.sort(reverse=True)
    linhas=[f"**{i}.** <@{uid}> — **{valor:,}** Espectros" for i,(valor,uid) in enumerate(dados[:10],1)]
    await slash_responder(interaction,embed=criar_embed("🏆 Ranking de Espectros","\n".join(linhas) if linhas else "Ainda não há saldos registrados."))

@bot.tree.command(name="botinfo", description="Mostra informações do SOMBRA AI")
async def slash_botinfo(interaction: discord.Interaction):
    e=criar_embed("🤖 SOMBRA AI", "Bot de moderação, diversão, comunidade e economia.")
    e.add_field(name="Biblioteca",value=f"discord.py {discord.__version__}",inline=True)
    e.add_field(name="Servidores",value=str(len(bot.guilds)),inline=True)
    e.add_field(name="Comandos Slash",value=str(len(bot.tree.get_commands())),inline=True)
    if bot.user: e.set_thumbnail(url=bot.user.display_avatar.url)
    await slash_responder(interaction,embed=e)

@bot.tree.command(name="unban", description="Remove o banimento de um usuário pelo ID")
@app_commands.default_permissions(ban_members=True)
async def slash_unban(interaction: discord.Interaction, usuario_id: str):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.ban_members: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    try: await interaction.guild.unban(discord.Object(id=int(usuario_id)))
    except (ValueError, discord.NotFound): return await slash_responder(interaction,"ID inválido ou usuário não está banido.",ephemeral=True)
    except discord.Forbidden: return await slash_responder(interaction,"Não tenho permissão para desbanir.",ephemeral=True)
    await slash_responder(interaction,f"✅ Usuário `{usuario_id}` desbanido.")

@bot.tree.command(name="desmutar", description="Remove o timeout de um membro")
@app_commands.default_permissions(moderate_members=True)
async def slash_desmutar(interaction: discord.Interaction, membro: discord.Member):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.moderate_members: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await membro.timeout(None, reason=f"Removido por {interaction.user}")
    await slash_responder(interaction,f"✅ Timeout removido de {membro.mention}.")

@bot.tree.command(name="slowmode", description="Define o modo lento do canal")
@app_commands.default_permissions(manage_channels=True)
async def slash_slowmode(interaction: discord.Interaction, segundos: app_commands.Range[int,0,21600]):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_channels: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await interaction.channel.edit(slowmode_delay=segundos)
    await slash_responder(interaction,f"🐢 Modo lento definido para **{segundos} segundo(s)**.")

@bot.tree.command(name="aviso", description="Registra um aviso para um membro")
@app_commands.default_permissions(moderate_members=True)
async def slash_aviso(interaction: discord.Interaction, membro: discord.Member, motivo: str):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.moderate_members: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    chave=f"{interaction.guild.id}:{membro.id}"; avisos.setdefault(chave,[]).append({"motivo":motivo[:500],"por":interaction.user.id,"em":agora().isoformat()}); salvar(ARQ_AVISOS,avisos)
    await slash_responder(interaction,f"⚠️ {membro.mention} recebeu um aviso: **{motivo[:500]}**")

@bot.tree.command(name="avisos", description="Consulta os avisos de um membro")
async def slash_avisos(interaction: discord.Interaction, membro: discord.Member):
    if not await slash_permitido(interaction): return
    lista=avisos.get(f"{interaction.guild.id}:{membro.id}",[])
    texto="\n".join(f"{i}. {x.get('motivo','Sem motivo')}" for i,x in enumerate(lista,1)) or "Nenhum aviso registrado."
    await slash_responder(interaction,embed=criar_embed(f"⚠️ Avisos de {membro.display_name}",texto),ephemeral=True)

@bot.tree.command(name="limparavisos", description="Apaga os avisos de um membro")
@app_commands.default_permissions(moderate_members=True)
async def slash_limparavisos(interaction: discord.Interaction, membro: discord.Member):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.moderate_members: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    avisos.pop(f"{interaction.guild.id}:{membro.id}",None); salvar(ARQ_AVISOS,avisos)
    await slash_responder(interaction,f"✅ Avisos de {membro.mention} removidos.")

@bot.tree.command(name="nick", description="Altera o apelido de um membro")
@app_commands.default_permissions(manage_nicknames=True)
async def slash_nick(interaction: discord.Interaction, membro: discord.Member, apelido: str):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_nicknames: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await membro.edit(nick=apelido[:32],reason=f"Alterado por {interaction.user}")
    await slash_responder(interaction,f"✅ Apelido de {membro.mention} atualizado.")

@bot.tree.command(name="darcargo", description="Adiciona um cargo a um membro")
@app_commands.default_permissions(manage_roles=True)
async def slash_darcargo(interaction: discord.Interaction, membro: discord.Member, cargo: discord.Role):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_roles: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    if cargo >= interaction.guild.me.top_role: return await slash_responder(interaction,"O cargo do bot precisa estar acima do cargo escolhido.",ephemeral=True)
    await membro.add_roles(cargo,reason=f"Adicionado por {interaction.user}")
    await slash_responder(interaction,f"✅ Cargo {cargo.mention} adicionado a {membro.mention}.")

@bot.tree.command(name="tirarcargo", description="Remove um cargo de um membro")
@app_commands.default_permissions(manage_roles=True)
async def slash_tirarcargo(interaction: discord.Interaction, membro: discord.Member, cargo: discord.Role):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_roles: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    if cargo >= interaction.guild.me.top_role: return await slash_responder(interaction,"O cargo do bot precisa estar acima do cargo escolhido.",ephemeral=True)
    await membro.remove_roles(cargo,reason=f"Removido por {interaction.user}")
    await slash_responder(interaction,f"✅ Cargo {cargo.mention} removido de {membro.mention}.")

@bot.tree.command(name="enquete", description="Cria uma enquete com opções separadas por |")
@app_commands.default_permissions(manage_messages=True)
async def slash_enquete(interaction: discord.Interaction, pergunta: str, opcoes: str):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_messages: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    itens=[x.strip() for x in opcoes.split('|') if x.strip()]
    if not 2<=len(itens)<=10: return await slash_responder(interaction,"Informe de 2 a 10 opções separadas por |.",ephemeral=True)
    emojis=["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
    e=criar_embed("📊 "+pergunta[:240]);
    for i,item in enumerate(itens): e.add_field(name=emojis[i],value=item[:250],inline=False)
    await interaction.response.send_message(embed=e); msg=await interaction.original_response()
    for emoji in emojis[:len(itens)]: await msg.add_reaction(emoji)

@bot.tree.command(name="convite", description="Cria um convite para este servidor")
async def slash_convite(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    canal=interaction.channel
    try: convite=await canal.create_invite(max_age=86400,max_uses=0,unique=True,reason=f"Solicitado por {interaction.user}")
    except discord.Forbidden: return await slash_responder(interaction,"Não tenho permissão para criar convites.",ephemeral=True)
    await slash_responder(interaction,f"🔗 Convite do servidor (24 horas): {convite.url}",ephemeral=True)

@bot.tree.command(name="banner", description="Mostra o banner do servidor")
async def slash_banner(interaction: discord.Interaction):
    if not await slash_permitido(interaction): return
    try: banner=await interaction.guild.fetch_banner()
    except discord.HTTPException: banner=None
    if not banner: return await slash_responder(interaction,"Este servidor não possui banner ou ele não está disponível.",ephemeral=True)
    e=criar_embed(f"🖼️ Banner de {interaction.guild.name}"); e.set_image(url=banner.url)
    await slash_responder(interaction,embed=e)

@bot.tree.command(name="dizer", description="Faz o bot publicar uma mensagem neste canal")
@app_commands.default_permissions(manage_messages=True)
async def slash_dizer(interaction: discord.Interaction, texto: str):
    if not await slash_permitido(interaction): return
    if not interaction.user.guild_permissions.manage_messages: return await slash_responder(interaction,"Sem permissão.",ephemeral=True)
    await interaction.channel.send(texto[:1900],allowed_mentions=discord.AllowedMentions.none())
    await slash_responder(interaction,"✅ Mensagem publicada.",ephemeral=True)

@bot.tree.command(name="crash", description="Joga Crash com Espectros virtuais")
async def slash_crash(interaction: discord.Interaction, quantidade: app_commands.Range[int,1,1000000000]):
    if not await slash_permitido(interaction): return
    ctx=SlashContext(interaction); ok,saldo=validar_aposta(ctx,quantidade)
    if not ok: return await slash_responder(interaction,str(saldo),ephemeral=True)
    mult=round(random.uniform(1.0,4.0),2) if random.random()<0.72 else 1.0
    retorno=int(quantidade*mult) if mult>1.25 else 0
    definir_saldo(ctx,interaction.user,saldo-quantidade+retorno)
    await slash_responder(interaction,f"📈 Crash encerrou em **{mult}x**. {'Você ganhou' if retorno else 'Você perdeu'}; retorno: **{retorno:,} Espectros**.")

# ================= INICIAR =================

if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise SystemExit("ERRO: configure DISCORD_TOKEN nas variáveis de ambiente do serviço.")
    if DISCORD_OWNER_ID <= 1554125379445199000:
        raise SystemExit("ERRO: configure seu ID numérico em DISCORD_OWNER_ID nas variáveis de ambiente.")
    bot.run(DISCORD_TOKEN)
