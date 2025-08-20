#!/usr/bin/env python3
import os
import csv
import time
import smtplib
import platform
import subprocess
from datetime import datetime, date
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders

# === usar backend sem GUI ===
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

# ================= CONFIGURAÇÃO =================
ARQUIVO_CSV = "wifi_relatorio.csv"
INTERVALO_SEG = 300  # 5 minutos
FILTRO_SSID = "NOME DA REDE" # altere aqui

EMAIL_REMETENTE = "SEU_EMAIL@gmail.com"  # altere aqui
EMAIL_DESTINO = "SEU_EMAIL@gmail.com"  # altere aqui
SMTP_SERVIDOR = "smtp.gmail.com"
SMTP_PORTA = 587
SENHA_APP = "SUA_SENHA_DE_APP_AQUI"  # altere aqui
# =================================================


def scan_wifi():
    sis = platform.system()
    redes = []

    if sis == "Linux":
        try:
            res = subprocess.check_output(
                ["nmcli", "-t", "-f", "SSID,BSSID,CHAN,SIGNAL", "dev", "wifi"],
                text=True
            )
            for linha in res.strip().split("\n"):
                if not linha:
                    continue
                partes = linha.split(":", 3)
                if len(partes) != 4:
                    continue
                ssid, bssid, canal, sinal = partes
                ssid = ssid.replace("\\:", ":")
                if FILTRO_SSID in ssid:
                    try:
                        redes.append([ssid, bssid, canal, int(sinal)])
                    except ValueError:
                        pass
        except Exception as e:
            print(f"[scan_wifi][Linux] erro: {e}")

    elif sis == "Windows":
        try:
            res = subprocess.check_output(
                ["netsh", "wlan", "show", "networks", "mode=bssid"],
                text=True
            )
            ssid_atual = None
            bssid_atual = None
            canal_atual = "-"
            for linha in res.splitlines():
                ln = linha.strip()
                if ln.startswith("SSID"):
                    ssid_atual = ln.split(":", 1)[1].strip() if ":" in ln else None
                    bssid_atual = None
                    canal_atual = "-"
                elif "BSSID" in ln:
                    bssid_atual = ln.split(":", 1)[1].strip() if ":" in ln else None
                elif ln.lower().startswith("canal") or ln.lower().startswith("channel"):
                    canal_atual = ln.split(":", 1)[1].strip() if ":" in ln else "-"
                elif ln.lower().startswith("sinal") or ln.lower().startswith("signal"):
                    val = ln.split(":", 1)[1].strip().replace("%", "") if ":" in ln else ""
                    try:
                        sinal = int(val)
                    except ValueError:
                        continue
                    if ssid_atual and FILTRO_SSID in ssid_atual and bssid_atual:
                        redes.append([ssid_atual, bssid_atual, canal_atual, sinal])
        except Exception as e:
            print(f"[scan_wifi][Windows] erro: {e}")
    else:
        print("Sistema não suportado.")

    return redes


def garantir_csv():
    if not os.path.exists(ARQUIVO_CSV):
        with open(ARQUIVO_CSV, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["DataHora", "SSID", "BSSID", "Canal", "Sinal"])


def salvar_relatorio(redes):
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not redes:
        print(f"[{agora}] Nenhuma rede '{FILTRO_SSID}' encontrada.")
        return
    with open(ARQUIVO_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for ssid, bssid, canal, sinal in redes:
            w.writerow([agora, ssid, bssid, canal, sinal])
    print(f"[{agora}] Salvo {len(redes)} entradas de redes '{FILTRO_SSID}'.")


def enviar_email_pdf(pdf_nome, dia):
    msg = MIMEMultipart()
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = EMAIL_DESTINO
    msg["Subject"] = f"Relatório Wi-Fi Estufa - {dia}"

    corpo = f"Segue em anexo o relatório diário das redes '{FILTRO_SSID}' ({dia})."
    msg.attach(MIMEText(corpo, "plain"))

    with open(pdf_nome, "rb") as f:
        parte = MIMEBase("application", "octet-stream")
        parte.set_payload(f.read())
    encoders.encode_base64(parte)
    parte.add_header("Content-Disposition", f"attachment; filename={pdf_nome}")
    msg.attach(parte)

    try:
        with smtplib.SMTP(SMTP_SERVIDOR, SMTP_PORTA) as server:
            server.starttls()
            server.login(EMAIL_REMETENTE, SENHA_APP)
            server.send_message(msg)
        print(f"[EMAIL] Relatório enviado para {EMAIL_DESTINO}")
    except Exception as e:
        print(f"[EMAIL] Erro ao enviar e-mail: {e}")


def gerar_pdf_do_dia(dia: date):
    alvo = dia.strftime("%Y-%m-%d")
    if not os.path.exists(ARQUIVO_CSV):
        return

    dados = []
    with open(ARQUIVO_CSV, "r", encoding="utf-8") as f:
        r = csv.reader(f)
        next(r, None)
        for datahora, ssid, bssid, canal, sinal in r:
            if datahora.startswith(alvo):
                try:
                    ts = datetime.strptime(datahora, "%Y-%m-%d %H:%M:%S")
                    dados.append((ts, ssid, bssid, canal, int(sinal)))
                except Exception:
                    continue

    if not dados:
        print(f"[PDF] Sem dados para {alvo}.")
        return

    por_ssid = {}
    for ts, ssid, bssid, canal, sinal in dados:
        por_ssid.setdefault(ssid, {"t": [], "s": []})
        por_ssid[ssid]["t"].append(ts)
        por_ssid[ssid]["s"].append(sinal)

    pdf_nome = f"relatorio_estufa_{alvo}.pdf"
    with PdfPages(pdf_nome) as pdf:
        fig = plt.figure(figsize=(11.69, 8.27))
        ax = fig.add_subplot(111)
        for ssid, vals in por_ssid.items():
            ax.plot(vals["t"], vals["s"], label=ssid, linewidth=1.5)
        ax.set_title(f"Sinal Wi-Fi - '{FILTRO_SSID}' ({alvo})")
        ax.set_xlabel("Horário")
        ax.set_ylabel("Sinal (%)")
        ax.grid(True, linestyle="--", alpha=0.3)
        ax.legend(loc="best")
        fig.autofmt_xdate()
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

    print(f"[PDF] Gerado: {pdf_nome}")

    # Envia por e-mail
    enviar_email_pdf(pdf_nome, alvo)


def main():
    print(f"Iniciando monitoramento das redes contendo '{FILTRO_SSID}' a cada 5 minutos...")
    garantir_csv()
    ultimo_dia = date.today()

    while True:
        redes = scan_wifi()
        salvar_relatorio(redes)

        hoje = date.today()
        if hoje != ultimo_dia:
            try:
                gerar_pdf_do_dia(ultimo_dia)
            finally:
                ultimo_dia = hoje

        time.sleep(INTERVALO_SEG)


if __name__ == "__main__":
    main()
