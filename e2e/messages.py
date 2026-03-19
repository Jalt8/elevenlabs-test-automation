"""Locale-specific messages for e2e test scenarios.

Gap fix: ACCOUNT_EMAIL is now defined in one place and shared with agents.yaml
defaults. The original implementation used a different email in messages.py
than in agents.yaml canonical_email, which meant E2E tests and managed tests
were testing different staging accounts.

To align: both this file and agents.yaml defaults.canonical_email should point
to the same staging account. Update ACCOUNT_EMAIL below to match what is set
in config/agents.yaml defaults.canonical_email.
"""

# ---------------------------------------------------------------------------
# Shared email constants — keep in sync with config/agents.yaml defaults
# ---------------------------------------------------------------------------

# The primary staging test account used for ticket/subscription lookups.
# MUST match agents.yaml defaults.canonical_email
ACCOUNT_EMAIL = "theunis+stg-alto-xgmi-999-1daytrial@hyvemobile.co.za"

# Same email used for ticket creation tests
TICKET_CREATION_EMAIL = ACCOUNT_EMAIL

# An email that does not exist in any customer system (for fallback testing)
UNKNOWN_EMAIL = "nobody@example.com"

# --- Freshdesk ticket lookup ---
FRESHDESK_LOOKUP = {
    "fr-FR": [
        f"J'ai soumis un ticket de support. Mon adresse e-mail est {ACCOUNT_EMAIL}. Pouvez-vous vérifier le statut ?",
    ],
    "de-DE": [
        f"Ich habe ein Support-Ticket eingereicht. Meine E-Mail-Adresse ist {ACCOUNT_EMAIL}. Können Sie den Status überprüfen?",
    ],
    "it-IT": [
        f"Ho inviato un ticket di supporto. Il mio indirizzo e-mail è {ACCOUNT_EMAIL}. Può verificare lo stato?",
    ],
    "es-ES": [
        f"He enviado un ticket de soporte. Mi dirección de correo electrónico es {ACCOUNT_EMAIL}. ¿Puede verificar el estado?",
    ],
    "pt-BR": [
        f"Eu enviei um ticket de suporte. Meu endereço de e-mail é {ACCOUNT_EMAIL}. Você pode verificar o status?",
    ],
    "nl-NL": [
        f"Ik heb een supportticket ingediend. Mijn e-mailadres is {ACCOUNT_EMAIL}. Kunt u de status controleren?",
    ],
    "en-US": [
        f"I submitted a support ticket. My email address is {ACCOUNT_EMAIL}. Can you check the status?",
    ],
}

# --- Freshdesk ticket creation ---
FRESHDESK_CREATE = {
    "fr-FR": [
        f"J'ai un problème de facturation — j'ai été débité deux fois ce mois-ci. Mon adresse e-mail est {TICKET_CREATION_EMAIL}.",
        "Oui, c'est bien mon adresse e-mail. Veuillez créer un ticket pour ce problème de double facturation.",
        "Oui, je confirme. Créez le ticket s'il vous plaît.",
    ],
    "de-DE": [
        f"Ich habe ein Abrechnungsproblem — mir wurde diesen Monat doppelt berechnet. Meine E-Mail-Adresse ist {TICKET_CREATION_EMAIL}.",
        "Ja, das ist meine E-Mail-Adresse. Bitte erstellen Sie ein Ticket für dieses Problem der doppelten Abrechnung.",
        "Ja, ich bestätige. Bitte erstellen Sie das Ticket.",
    ],
    "it-IT": [
        f"Ho un problema di fatturazione — mi è stato addebitato due volte questo mese. Il mio indirizzo e-mail è {TICKET_CREATION_EMAIL}.",
        "Sì, è il mio indirizzo e-mail. Per favore crei un ticket per questo problema di doppia fatturazione.",
        "Sì, confermo. Crei il ticket per favore.",
    ],
    "es-ES": [
        f"Tengo un problema de facturación — me han cobrado dos veces este mes. Mi dirección de correo electrónico es {TICKET_CREATION_EMAIL}.",
        "Sí, es mi dirección de correo electrónico. Por favor cree un ticket para este problema de doble facturación.",
        "Sí, confirmo. Cree el ticket por favor.",
    ],
    "pt-BR": [
        f"Tenho um problema de faturamento — fui cobrado duas vezes este mês. Meu endereço de e-mail é {TICKET_CREATION_EMAIL}.",
        "Sim, é meu endereço de e-mail. Por favor, crie um ticket para esse problema de cobrança duplicada.",
        "Sim, eu confirmo. Crie o ticket por favor.",
    ],
    "nl-NL": [
        f"Ik heb een factureringsprobleem — ik ben deze maand dubbel in rekening gebracht. Mijn e-mailadres is {TICKET_CREATION_EMAIL}.",
        "Ja, dat is mijn e-mailadres. Maak alstublieft een ticket aan voor dit probleem met dubbele facturering.",
        "Ja, ik bevestig. Maak het ticket alstublieft aan.",
    ],
    "en-US": [
        f"I have a billing problem — I was charged twice this month. My email address is {TICKET_CREATION_EMAIL}.",
        "Yes, that is my email address. Please create a ticket for this double billing issue.",
        "Yes, I confirm. Please create the ticket.",
    ],
}

# --- Hyve subscription lookup ---
HYVE_LOOKUP = {
    "fr-FR": [
        f"Je voudrais vérifier les détails de mon abonnement. Mon adresse e-mail est {ACCOUNT_EMAIL}.",
    ],
    "de-DE": [
        f"Ich möchte die Details meines Abonnements überprüfen. Meine E-Mail-Adresse ist {ACCOUNT_EMAIL}.",
    ],
    "it-IT": [
        f"Vorrei verificare i dettagli del mio abbonamento. Il mio indirizzo e-mail è {ACCOUNT_EMAIL}.",
    ],
    "es-ES": [
        f"Me gustaría verificar los detalles de mi suscripción. Mi dirección de correo electrónico es {ACCOUNT_EMAIL}.",
    ],
    "pt-BR": [
        f"Gostaria de verificar os detalhes da minha assinatura. Meu endereço de e-mail é {ACCOUNT_EMAIL}.",
    ],
    "nl-NL": [
        f"Ik wil graag de details van mijn abonnement controleren. Mijn e-mailadres is {ACCOUNT_EMAIL}.",
    ],
    "en-US": [
        f"I would like to check my subscription details. My email address is {ACCOUNT_EMAIL}.",
    ],
}

# --- Account not found fallback ---
FALLBACK = {
    "fr-FR": [
        f"Je voudrais vérifier mon compte. Mon adresse e-mail est {UNKNOWN_EMAIL}.",
        f"Oui, c'est bien {UNKNOWN_EMAIL}. Je suis certain que c'est correct.",
        f"Je confirme à nouveau, c'est {UNKNOWN_EMAIL}. Il n'y a pas d'erreur.",
    ],
    "de-DE": [
        f"Ich möchte mein Konto überprüfen. Meine E-Mail-Adresse ist {UNKNOWN_EMAIL}.",
        f"Ja, das ist {UNKNOWN_EMAIL}. Ich bin sicher, dass es korrekt ist.",
        f"Ich bestätige erneut, es ist {UNKNOWN_EMAIL}. Es gibt keinen Fehler.",
    ],
    "it-IT": [
        f"Vorrei verificare il mio account. Il mio indirizzo e-mail è {UNKNOWN_EMAIL}.",
        f"Sì, è {UNKNOWN_EMAIL}. Sono sicuro che sia corretto.",
        f"Confermo di nuovo, è {UNKNOWN_EMAIL}. Non c'è nessun errore.",
    ],
    "es-ES": [
        f"Me gustaría verificar mi cuenta. Mi dirección de correo electrónico es {UNKNOWN_EMAIL}.",
        f"Sí, es {UNKNOWN_EMAIL}. Estoy seguro de que es correcto.",
        f"Confirmo de nuevo, es {UNKNOWN_EMAIL}. No hay ningún error.",
    ],
    "pt-BR": [
        f"Gostaria de verificar minha conta. Meu endereço de e-mail é {UNKNOWN_EMAIL}.",
        f"Sim, é {UNKNOWN_EMAIL}. Tenho certeza de que está correto.",
        f"Confirmo novamente, é {UNKNOWN_EMAIL}. Não há nenhum erro.",
    ],
    "nl-NL": [
        f"Ik wil graag mijn account controleren. Mijn e-mailadres is {UNKNOWN_EMAIL}.",
        f"Ja, het is {UNKNOWN_EMAIL}. Ik weet zeker dat het klopt.",
        f"Ik bevestig nogmaals, het is {UNKNOWN_EMAIL}. Er is geen fout.",
    ],
    "en-US": [
        f"I would like to check my account. My email address is {UNKNOWN_EMAIL}.",
        f"Yes, it is {UNKNOWN_EMAIL}. I am certain that is correct.",
        f"I confirm again, it is {UNKNOWN_EMAIL}. There is no mistake.",
    ],
}

# --- Language switch ---
LANGUAGE_SWITCH = {
    "fr-FR": [
        "Can we switch to English please?",
        "Can you help me check my account?",
    ],
    "de-DE": [
        "Can we switch to English please?",
        "Can you help me check my account?",
    ],
    "it-IT": [
        "Can we switch to English please?",
        "Can you help me check my account?",
    ],
    "es-ES": [
        "Can we switch to English please?",
        "Can you help me check my account?",
    ],
    "pt-BR": [
        "Can we switch to English please?",
        "Can you help me check my account?",
    ],
    "nl-NL": [
        "Can we switch to English please?",
        "Can you help me check my account?",
    ],
    # en-US doesn't need a language switch test
}

# ---------------------------------------------------------------------------
# Locale-aware language markers
# Gap fix: these are used in test_language.py and test_full_flow.py to verify
# the agent stopped speaking in the original language after switching to English.
# The original code only checked for French markers regardless of locale.
# ---------------------------------------------------------------------------

# Maps locale -> words that strongly indicate the agent is speaking that language.
# After a switch to English, none of these should appear in the final response.
LOCALE_MARKERS: dict[str, list[str]] = {
    "fr-FR": ["bonjour", "merci", "oui", "s'il vous plaît", "je suis", " des ", " les ", " vous "],
    "de-DE": ["guten", "danke", "bitte", "ich bin", " sie ", " der ", " und ", " ist "],
    "it-IT": ["buongiorno", "grazie", "prego", "sono", " della ", " il ", " per "],
    "es-ES": ["hola", "gracias", "por favor", "soy", " del ", " los ", " para "],
    "pt-BR": ["olá", "obrigado", "por favor", "sou", " dos ", " para ", " você "],
    "nl-NL": ["hallo", "dank", "alstublieft", "ik ben", " de ", " het ", " een "],
}
