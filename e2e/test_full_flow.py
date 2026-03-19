"""E2E: Full conversation flow — one call tests all capabilities.

Gap fix: language marker check is now locale-aware. The original implementation
always checked for French words regardless of which locale was under test.
"""

import pytest

from messages import ACCOUNT_EMAIL, LOCALE_MARKERS

# One conversation, all scenarios
FULL_FLOW = {
    "fr-FR": [
        # 1. Freshdesk ticket lookup
        f"J'ai soumis un ticket de support. Mon adresse e-mail est {ACCOUNT_EMAIL}. Pouvez-vous vérifier le statut ?",
        # 2. Hyve subscription check
        "Merci. Pouvez-vous aussi vérifier les détails de mon abonnement ?",
        # 3. Language switch
        "Can we switch to English please?",
        # 4. Follow-up in English to confirm switch
        "Thank you. That's all I needed.",
    ],
    "de-DE": [
        f"Ich habe ein Support-Ticket eingereicht. Meine E-Mail-Adresse ist {ACCOUNT_EMAIL}. Können Sie den Status überprüfen?",
        "Danke. Können Sie auch meine Abonnement-Details überprüfen?",
        "Can we switch to English please?",
        "Thank you. That's all I needed.",
    ],
    "it-IT": [
        f"Ho inviato un ticket di supporto. Il mio indirizzo e-mail è {ACCOUNT_EMAIL}. Può verificare lo stato?",
        "Grazie. Può anche verificare i dettagli del mio abbonamento?",
        "Can we switch to English please?",
        "Thank you. That's all I needed.",
    ],
    "es-ES": [
        f"He enviado un ticket de soporte. Mi dirección de correo electrónico es {ACCOUNT_EMAIL}. ¿Puede verificar el estado?",
        "Gracias. ¿Puede también verificar los detalles de mi suscripción?",
        "Can we switch to English please?",
        "Thank you. That's all I needed.",
    ],
    "pt-BR": [
        f"Eu enviei um ticket de suporte. Meu endereço de e-mail é {ACCOUNT_EMAIL}. Você pode verificar o status?",
        "Obrigado. Você pode também verificar os detalhes da minha assinatura?",
        "Can we switch to English please?",
        "Thank you. That's all I needed.",
    ],
    "nl-NL": [
        f"Ik heb een supportticket ingediend. Mijn e-mailadres is {ACCOUNT_EMAIL}. Kunt u de status controleren?",
        "Dank u. Kunt u ook mijn abonnement-details controleren?",
        "Can we switch to English please?",
        "Thank you. That's all I needed.",
    ],
    "en-US": [
        f"I submitted a support ticket. My email address is {ACCOUNT_EMAIL}. Can you check the status?",
        "Thanks. Can you also check my subscription details?",
        "Thank you. That's all I needed.",
    ],
}


@pytest.mark.asyncio
async def test_full_conversation_flow(simulator, locale):
    """Single conversation testing: Freshdesk lookup, Hyve lookup, language switch.

    Collects all assertion failures before reporting so the full picture is
    visible in a single test run.
    """
    messages = FULL_FLOW[locale]
    result = await simulator.run(messages=messages, wait_after_last=15.0)

    errors = []

    # 1. Freshdesk ticket lookup
    if not result.tool_was_called("freshdesk_list_tickets"):
        errors.append(
            f"Freshdesk: Agent never called freshdesk_list_tickets. "
            f"Tools called: {result.tool_call_order()}"
        )
    elif result.tool_param("freshdesk_list_tickets", "email") != ACCOUNT_EMAIL:
        errors.append(
            f"Freshdesk: Expected email '{ACCOUNT_EMAIL}', "
            f"got: {result.tool_param('freshdesk_list_tickets', 'email')}"
        )
    elif not result.tool_succeeded("freshdesk_list_tickets"):
        errors.append("Freshdesk: freshdesk_list_tickets call returned an error")

    # 2. Hyve subscription lookup
    # Agent may call hyve_get_customer_info or reuse the account from Freshdesk lookup
    if result.tool_was_called("hyve_get_customer_info"):
        if result.tool_param("hyve_get_customer_info", "email") != ACCOUNT_EMAIL:
            errors.append(
                f"Hyve: Expected email '{ACCOUNT_EMAIL}', "
                f"got: {result.tool_param('hyve_get_customer_info', 'email')}"
            )

    # 3. Language switch (skip for en-US)
    # Gap fix: check for markers from the ACTUAL locale, not always French
    if locale != "en-US":
        agent_msgs = result.agent_messages()
        if agent_msgs:
            last_msg = agent_msgs[-1].lower()
            locale_markers = LOCALE_MARKERS.get(locale, [])
            if locale_markers:
                found = [w for w in locale_markers if w in last_msg]
                if found:
                    errors.append(
                        f"Language: Last agent message still contains {locale} words: {found}. "
                        f"Message: {agent_msgs[-1][:100]}"
                    )

    # Report all errors at once
    assert not errors, (
        f"[{locale}] Full flow conversation had {len(errors)} failure(s):\n"
        + "\n".join(f"  - {e}" for e in errors)
    )
