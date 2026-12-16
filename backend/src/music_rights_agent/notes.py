"""Fixed texts the code writes into a report or an upload pack, in the run's language.

The model writes its own sentences in the language of the request (graph/prompts.py); the notes
below are the sentences the CODE adds: why a check stopped, that a quote could not be verified,
that the budget ran out, the headings of the upload pack file. They are looked up, never
translated on the fly, and the English text of every key is exactly the text the code wrote before
there were languages (the evals and their tests read it). Enum values and field names inside a
note ("unclear", "allowed_with_conditions") stay as they are: they name the API's values.
"""

from music_rights_agent.schemas.track import Language

EN, DE, KO = Language.EN, Language.DE, Language.KO

TEXTS: dict[str, dict[Language, str]] = {
    # --- checks of a finding (graph/checks.py): appended to the model's own sentence ---
    "unverified": {
        EN: " [Set to unclear: none of the cited quotes could be verified in the policy text.]",
        DE: " [Auf unclear gesetzt: Keines der zitierten Zitate ließ sich im Richtlinientext"
            " überprüfen.]",
        KO: " [unclear로 변경됨: 인용된 문구 중 정책 본문에서 확인된 것이 없습니다.]",
    },
    "actions": {
        EN: " [Set to allowed_with_conditions: the finding lists required actions.]",
        DE: " [Auf allowed_with_conditions gesetzt: Das Ergebnis nennt erforderliche"
            " Maßnahmen.]",
        KO: " [allowed_with_conditions로 변경됨: 이 결과에 필수 조치가 나열되어 있습니다.]",
    },
    "conditions": {
        EN: " [Set to conditional: the finding lists monetization conditions.]",
        DE: " [Auf conditional gesetzt: Das Ergebnis nennt Bedingungen für die"
            " Monetarisierung.]",
        KO: " [conditional로 변경됨: 이 결과에 수익화 조건이 나열되어 있습니다.]",
    },
    "no_condition": {
        EN: " [Set to unclear: conditional, but no condition is stated.]",
        DE: " [Auf unclear gesetzt: conditional, aber es ist keine Bedingung genannt.]",
        KO: " [unclear로 변경됨: conditional이지만 명시된 조건이 없습니다.]",
    },
    # --- a check that stopped or failed (graph/agent.py) ---
    "failed": {
        EN: "The check could not be completed.",
        DE: "Die Prüfung konnte nicht abgeschlossen werden.",
        KO: "점검을 완료할 수 없었습니다.",
    },
    "timeout": {
        EN: "Check stopped: timed out after {seconds} s.",
        DE: "Prüfung abgebrochen: Zeitüberschreitung nach {seconds} s.",
        KO: "점검이 중단되었습니다: {seconds}초 후 시간이 초과되었습니다.",
    },
    "model_limit": {
        EN: "Check stopped: model call limit ({limit}) reached.",
        DE: "Prüfung abgebrochen: Limit für Modellaufrufe ({limit}) erreicht.",
        KO: "점검이 중단되었습니다: 모델 호출 한도({limit}회)에 도달했습니다.",
    },
    "tool_limit": {
        EN: "Check stopped: search call limit ({limit}) reached.",
        DE: "Prüfung abgebrochen: Limit für Suchaufrufe ({limit}) erreicht.",
        KO: "점검이 중단되었습니다: 검색 호출 한도({limit}회)에 도달했습니다.",
    },
    "no_answer": {
        EN: "Check failed: the model returned no structured answer.",
        DE: "Prüfung fehlgeschlagen: Das Modell hat keine strukturierte Antwort geliefert.",
        KO: "점검에 실패했습니다: 모델이 구조화된 답변을 반환하지 않았습니다.",
    },
    "refused": {
        EN: "Check refused: the model provider's content filter declined to answer, so this "
            "check was not assessed. This is not a verdict. Reword the notes field or run the "
            "check again, and have a person look at it.",
        DE: "Prüfung abgelehnt: Der Inhaltsfilter des Modellanbieters hat die Antwort verweigert, "
            "deshalb wurde diese Prüfung nicht bewertet. Das ist kein Ergebnis. Formuliere das "
            "Notizfeld um oder starte die Prüfung erneut, und lass eine Person darauf schauen.",
        KO: "점검이 거부되었습니다: 모델 제공업체의 콘텐츠 필터가 답변을 거부하여 이 점검은 "
            "평가되지 않았습니다. 판정이 아닙니다. 메모 내용을 바꾸거나 점검을 다시 실행하고, "
            "사람이 확인해 주세요.",
    },
    "retry_one": {EN: "after 1 retry", DE: "nach 1 Wiederholung", KO: "재시도 1회 후"},
    "retry_many": {
        EN: "after {count} retries", DE: "nach {count} Wiederholungen", KO: "재시도 {count}회 후",
    },
    "node_attempt": {
        EN: "node attempt {attempt} of {total}",
        DE: "Versuch {attempt} von {total}",
        KO: "{total}회 중 {attempt}번째 시도",
    },
    # --- the report (graph/nodes/report.py, license.py) ---
    "not_checked": {
        EN: "not checked: budget limit",
        DE: "nicht geprüft: Budgetgrenze",
        KO: "점검하지 않음: 예산 한도",
    },
    "budget": {
        EN: "budget limit reached ({cost} >= {limit}); not checked: {names}",
        DE: "Budgetgrenze erreicht ({cost} >= {limit}); nicht geprüft: {names}",
        KO: "예산 한도에 도달했습니다({cost} >= {limit}). 점검하지 않음: {names}",
    },
    "no_terms": {
        EN: "No terms for this tool in the knowledge base",
        DE: "Für dieses Tool liegen in der Wissensbasis keine Nutzungsbedingungen vor",
        KO: "이 도구의 이용 약관이 지식 베이스에 없습니다",
    },
    # --- the upload pack: why a platform has no pack (upload_pack/select.py, verify.py) ---
    "pack_not_in_report": {
        EN: "this platform has no check in the report",
        DE: "für diese Plattform gibt es im Bericht keine Prüfung",
        KO: "이 플랫폼에 대한 점검이 보고서에 없습니다",
    },
    "pack_not_finished": {
        EN: "its check did not finish, so there is no finding to base a pack on",
        DE: "die Prüfung wurde nicht abgeschlossen, daher gibt es kein Ergebnis für ein Paket",
        KO: "점검이 끝나지 않아 업로드 팩의 근거가 될 결과가 없습니다",
    },
    "pack_not_allowed": {
        EN: "the final verdict is not allowed: fix the required actions of the report first",
        DE: "die endgültige Bewertung ist „nicht erlaubt“: Erledige zuerst die erforderlichen "
            "Maßnahmen des Berichts",
        KO: "최종 판정이 '허용 안 됨'입니다. 먼저 보고서의 필수 조치를 해결해 주세요",
    },
    "pack_no_entry": {
        EN: "the model returned no pack for this platform",
        DE: "das Modell hat für diese Plattform kein Paket geliefert",
        KO: "모델이 이 플랫폼의 업로드 팩을 반환하지 않았습니다",
    },
    # --- the upload pack as a Markdown file (upload_pack/markdown.py) ---
    "md_title": {
        EN: "Upload pack: {title} by {artist}",
        DE: "Upload-Paket: {title} von {artist}",
        KO: "업로드 팩: {artist}의 {title}",
    },
    "md_disclaimer": {
        EN: "Not legal advice.", DE: "Keine Rechtsberatung.", KO: "법률 자문이 아닙니다.",
    },
    "md_final_verdict": {
        EN: "Final verdict: {verdict}", DE: "Endgültige Bewertung: {verdict}",
        KO: "최종 판정: {verdict}",
    },
    "md_disclosure": {
        EN: "AI disclosure (copy and paste)",
        DE: "KI-Kennzeichnung (zum Kopieren)",
        KO: "AI 공개 문구 (복사해서 붙여넣기)",
    },
    "md_based_on": {EN: "Based on:", DE: "Grundlage:", KO: "근거:"},
    "md_checklist": {EN: "Upload checklist", DE: "Upload-Checkliste", KO: "업로드 체크리스트"},
    "md_from": {EN: "From the {origin}", DE: "Aus: {origin}", KO: "출처: {origin}"},
    "md_not_included": {EN: "Not included", DE: "Nicht enthalten", KO: "포함되지 않음"},
    "md_origin": {
        EN: "{name} check, {kind}", DE: "Prüfung {name}, {kind}", KO: "{name} 점검, {kind}",
    },
    "kind_obligation": {
        EN: "required action", DE: "erforderliche Maßnahme", KO: "필수 조치",
    },
    "kind_monetization_condition": {
        EN: "monetization condition", DE: "Monetarisierungsbedingung", KO: "수익화 조건",
    },
    "kind_evidence": {EN: "policy quote", DE: "Richtlinien-Zitat", KO: "정책 인용문"},
    "name_license": {EN: "AI tool license", DE: "Lizenz des KI-Tools", KO: "AI 도구 라이선스"},
    "name_youtube_channel": {
        EN: "YouTube (channel)", DE: "YouTube (Kanal)", KO: "YouTube(채널)",
    },
    "verdict_allowed": {EN: "Allowed", DE: "Erlaubt", KO: "허용"},
    "verdict_allowed_with_conditions": {
        EN: "Allowed with conditions", DE: "Erlaubt mit Auflagen", KO: "조건부 허용",
    },
    "verdict_not_allowed": {EN: "Not allowed", DE: "Nicht erlaubt", KO: "허용 안 됨"},
    "verdict_unclear": {EN: "Unclear", DE: "Unklar", KO: "불명확"},
}


def text(key: str, language: Language = Language.EN, **values: object) -> str:
    """The fixed text `key` in `language`, with `{placeholders}` filled in from `values`."""
    template = TEXTS[key][language]
    return template.format(**values) if values else template
