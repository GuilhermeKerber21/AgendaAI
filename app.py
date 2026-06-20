import os
import requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv
import anthropic

# Carrega as variáveis do arquivo .env
load_dotenv()

app = Flask(__name__)

# Configurações extraídas do .env
TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

# Cliente da API do Claude
claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# Dicionário que guarda o histórico de cada usuário em memória
# Formato: { "5551999999999": [ {role, content}, ... ] }
historico_conversas = {}

# Personalidade/instruções do bot (system prompt)
SYSTEM_PROMPT = """Você é um assistente virtual simpático e prestativo do WhatsApp.
Responda sempre em português, de forma clara e objetiva.
Seja cordial mas direto. Evite respostas muito longas."""


@app.route("/", methods=["GET"])
def index():
    return "Bot do WhatsApp com Claude está online e operando! 🤖", 200


# Rota do Webhook (Validação e Recebimento)
@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    # VERIFICAÇÃO DO WEBHOOK (Quando a Meta testa o link)
    if request.method == "GET":
        mode = request.args.get("hub.mode")
        token = request.args.get("hub.verify_token")
        challenge = request.args.get("hub.challenge")

        if mode and token:
            if mode == "subscribe" and token == VERIFY_TOKEN:
                print("WEBHOOK_VERIFIED SUCESSO!")
                return challenge, 200
            else:
                return "Forbidden", 403

    # RECEBIMENTO DE MENSAGENS (Quando o usuário manda mensagem)
    elif request.method == "POST":
        body = request.get_json()

        print("\n--- NOVA MENSAGEM RECEBIDA ---")
        print(body)

        try:
            if body.get("object") and body.get("entry"):
                for entry in body["entry"]:
                    for change in entry.get("changes", []):
                        value = change.get("value", {})
                        if "messages" in value:
                            for message in value["messages"]:
                                # Ignora mensagens que não sejam de texto
                                if message.get("type") != "text":
                                    continue

                                user_phone = message["from"]
                                message_text = message.get("text", {}).get("body", "")

                                print(f"Usuário ({user_phone}) disse: {message_text}")

                                # Gera resposta com o Claude
                                resposta = perguntar_ao_claude(user_phone, message_text)

                                # Envia a resposta ao usuário
                                responder_usuario(user_phone, resposta)

        except Exception as e:
            print(f"Erro ao processar mensagem: {e}")

        return jsonify({"status": "ok"}), 200


def perguntar_ao_claude(user_phone: str, nova_mensagem: str) -> str:
    """
    Envia a mensagem ao Claude mantendo o histórico da conversa por usuário.
    Retorna o texto da resposta gerada.
    """

    # Inicializa o histórico se for a primeira mensagem do usuário
    if user_phone not in historico_conversas:
        historico_conversas[user_phone] = []

    # Adiciona a nova mensagem do usuário ao histórico
    historico_conversas[user_phone].append({
        "role": "user",
        "content": nova_mensagem
    })

    # Limita o histórico às últimas 20 mensagens para não estourar o contexto
    historico = historico_conversas[user_phone][-20:]

    try:
        response = claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=historico
        )

        resposta_texto = response.content[0].text

        # Salva a resposta do Claude no histórico
        historico_conversas[user_phone].append({
            "role": "assistant",
            "content": resposta_texto
        })

        return resposta_texto

    except Exception as e:
        print(f"Erro ao chamar a API do Claude: {e}")
        return "Desculpe, tive um problema interno. Tente novamente em instantes. 🙏"


def responder_usuario(to_phone: str, text_to_send: str):
    """Envia uma mensagem de texto de volta ao usuário via API da Meta."""

    url = f"https://graph.facebook.com/v20.0/{PHONE_NUMBER_ID}/messages"

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json"
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {
            "body": text_to_send
        }
    }

    response = requests.post(url, json=payload, headers=headers)

    if response.status_code == 200:
        print(f"Resposta enviada com sucesso para {to_phone}!")
    else:
        print(f"Falha ao enviar resposta: {response.status_code}")
        print(response.text)


if __name__ == "__main__":
    app.run(port=5000, debug=True)
