# app/services/coach.py
from __future__ import annotations

from textwrap import dedent
from typing import List, Dict, Optional
import logging

from openai import OpenAI

from app.core.config import get_settings
from app.schemas.analysis import BudgetAnalysis
from app.models.user_profile import UserProfile

logger = logging.getLogger(__name__)
settings = get_settings()

OPENAI_MODEL = "gpt-4.1-mini"  # 👈 modèle valide


# ----------------------------------------------------
# Fallback historique (utilisé pour le message unique)
# ----------------------------------------------------
def _fallback_message(analysis: BudgetAnalysis) -> str:
    """Message simple si l'API OpenAI n'est pas configurée (coach 'statique')."""
    if analysis.status == "over":
        return (
            "Tu as dépassé ton budget global ce mois-ci. "
            "Regarde surtout les enveloppes en rouge et vois celles où tu peux réduire le plus facilement."
        )
    if analysis.status == "warning":
        return (
            "Tu es proche de la limite de ton budget global ce mois-ci. "
            "Fais attention sur les catégories en orange pour finir le mois sereinement."
        )
    return "Ton budget est globalement sous contrôle ce mois-ci. Continue comme ça !"


# ----------------------------------------------------
# 1) API historique : message de coach à partir du BudgetAnalysis
#    (utilisé par le job de notif, le dashboard, etc.)
# ----------------------------------------------------
def generate_coach_message(analysis: BudgetAnalysis) -> str:
    """
    Utilise un LLM pour générer un message de coach financier
    à partir de l'analyse chiffrée (mode non-chat).
    """

    if not settings.OPENAI_API_KEY:
        logger.warning("OPENAI_API_KEY manquante → fallback coach message.")
        return _fallback_message(analysis)

    client = OpenAI(api_key=settings.OPENAI_API_KEY)

    # 🔹 Petit bloc texte en plus si on a un résumé CASH
    cash_block = ""
    if analysis.cash_summary is not None:
        cs = analysis.cash_summary
        cash_block = dedent(
            f"""
            Dépenses cash du mois :
            - Total cash : {cs.total_cash_month:.2f} {analysis.currency}
            - Part du cash dans les dépenses : {cs.cash_share_of_spent:.1f} %
            - Dépense cash moyenne les jours où il y a eu du cash : {cs.avg_cash_per_day:.2f} {analysis.currency}
            - Nombre de journées avec cash nettement au-dessus de la moyenne : {cs.heavy_cash_days}
            - Catégorie cash principale : {cs.top_cash_category or "non déterminée"}
            """
        )

    system_prompt = dedent("""
        Tu es un coach financier bienveillant et concret.
        Tu t'adresses à une personne lambda, pas experte en finance.
        Style : direct, clair, motivant, sans jargon technique.
        Réponse en français, en 1 à 3 paragraphes max, phrases courtes.
    """)

    user_prompt = dedent(f"""
        Voici l'analyse d'un budget mensuel d'un utilisateur.

        Données globales :
        - Année / mois : {analysis.year}-{analysis.month:02d}
        - Devise : {analysis.currency}
        - Budget total prévu : {analysis.total_planned:.2f}
        - Dépenses totales : {analysis.total_spent:.2f}
        - Statut global : {analysis.status}

        Enveloppes :
        {[
            {
                "name": e.name,
                "planned": e.planned_amount,
                "spent": e.spent_amount,
                "status": e.status,
                "delta": e.delta,
                "delta_percentage": e.delta_percentage,
            }
            for e in analysis.envelopes
        ]}

        {cash_block if cash_block else "Il peut y avoir des dépenses en cash mais elles ne sont pas détaillées ici."}

        Sur cette base, écris un message personnalisé qui :
        - commence par saluer l'utilisateur ("Salut, ...")
        - résume en une phrase la situation globale
        - met en avant 2 à 3 points importants (dépassements, risques, bonnes nouvelles)
        - inclut un petit paragraphe spécifique sur les dépenses en cash si les montants sont significatifs
          (par exemple si la part du cash dépasse 10 % des dépenses ou s'il y a plusieurs journées 'lourdes')
        - propose 2 ou 3 conseils concrets et réalistes pour le mois à venir
        - reste positif même en cas de dépassement.

        Ne renvoie que le texte du message, sans liste JSON ni balises techniques.
    """)

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
            max_tokens=400,
        )

        content = response.choices[0].message.content
        return content.strip() if content else _fallback_message(analysis)
    except Exception as e:
        logger.error("Erreur lors de l'appel OpenAI (generate_coach_message)", exc_info=e)
        return _fallback_message(analysis)


# ----------------------------------------------------
# 2) Nouveau : service pour le mode "chat" du coach IA
# ----------------------------------------------------
def _fallback_chat_reply(
    user_message: str,
    analysis: Optional[BudgetAnalysis] = None,
) -> str:
    """Réponse simple si pas d'API OpenAI pour le mode chat."""
    if analysis is None:
        return (
            "Je n'ai pas accès au détail de ton budget, "
            "mais je peux déjà te conseiller d'essayer de lister tes dépenses fixes, "
            "tes dépenses variables, et de te fixer un petit objectif d'épargne mensuel 😊"
        )

    base = _fallback_message(analysis)
    return f"{base} Tu viens de me dire : « {user_message} ». Garde ces points en tête pour tes décisions du mois."


def generate_coach_reply(
    user_message: str,
    *,
    analysis: Optional[BudgetAnalysis] = None,
    profile: Optional[UserProfile] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> str:
    """
    Génère une réponse de coach en mode "chat".
    """

    if not settings.OPENAI_API_KEY:
        logger.warning("OPENAI_API_KEY manquante → fallback coach chat.")
        return _fallback_chat_reply(user_message, analysis)

    client = OpenAI(api_key=settings.OPENAI_API_KEY)

    system_prompt = dedent("""
        Tu es un coach financier personnel, bienveillant et pédagogue.
        Tu t'adresses à une personne non experte, avec un ton simple et motivant.
        Tu aides à gérer le budget, les dépenses quotidiennes et l'épargne.
        Tu réponds en français, en 2 à 5 phrases courtes maximum.
        Tu peux poser une question pour faire réfléchir l'utilisateur, mais une seule à la fois.
    """)

    context_parts: List[str] = []

    if analysis is not None:
        context_parts.append(
            f"Budget du mois {analysis.month}/{analysis.year} en {analysis.currency} : "
            f"prévu={analysis.total_planned:.2f}, dépensé={analysis.total_spent:.2f}, statut={analysis.status}."
        )
        if analysis.envelopes:
            top_envs = analysis.envelopes[:3]
            env_summary = ", ".join(
                f"{e.name}: {e.spent_amount:.0f}/{e.planned_amount:.0f} ({e.status})"
                for e in top_envs
            )
            context_parts.append(f"Enveloppes clés : {env_summary}.")

        # 🔹 Ajout du contexte sur les dépenses cash si disponibles
        if analysis.cash_summary is not None:
            cs = analysis.cash_summary
            context_parts.append(
                "Résumé cash : "
                f"total_cash={cs.total_cash_month:.2f} {analysis.currency}, "
                f"part_cash={cs.cash_share_of_spent:.1f} %, "
                f"moyenne_jour_cash={cs.avg_cash_per_day:.2f} {analysis.currency}, "
                f"jours_cash_lourds={cs.heavy_cash_days}, "
                f"catégorie_cash_principale={cs.top_cash_category or 'non déterminée'}."
            )

    if profile is not None:
        context_parts.append(
            f"Profil utilisateur : risque={profile.risk_level}, "
            f"objectif principal={profile.main_goal}, "
            f"taux d'épargne cible={profile.saving_rate_target}, "
            f"fonds d'urgence={'oui' if profile.has_emergency_fund else 'non'}."
        )

    if history:
        last_msgs = history[-4:]
        hist_txt = []
        for msg in last_msgs:
            r = msg.get("role", "user")
            c = msg.get("content", "")
            c_short = c[:200]
            hist_txt.append(f"{r}: {c_short}")
        context_parts.append(
            "Historique récent du dialogue :\n" + "\n".join(hist_txt)
        )

    context_text = "\n".join(context_parts) if context_parts else "Pas encore de contexte budgétaire détaillé."

    user_prompt = dedent(f"""
        Contexte financier :
        {context_text}

        Message de l'utilisateur :
        \"{user_message}\"

        Consigne :
        - Donne un conseil clair et pragmatique par rapport à sa situation.
        - Évite le jargon technique et les pourcentages trop théoriques.
        - Si l'utilisateur parle d'une dépense précise, aide-le à la remettre en perspective par rapport à son budget.
        - Si le cash semble important (par exemple part_cash > 10 % ou plusieurs jours cash lourds),
          mentionne-le dans ta réponse et propose une petite action concrète pour mieux le suivre.
        - Tu peux proposer une petite action concrète à faire dans les 24h.
        - Pose au maximum UNE seule question de suivi à la fin, si utile.
    """)

    try:
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
            max_tokens=350,
        )
        content = resp.choices[0].message.content
        return content.strip() if content else _fallback_chat_reply(user_message, analysis)
    except Exception as e:
        logger.error("Erreur lors de l'appel OpenAI (generate_coach_reply)", exc_info=e)
        return _fallback_chat_reply(user_message, analysis)