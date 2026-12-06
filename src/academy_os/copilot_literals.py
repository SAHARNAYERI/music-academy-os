"""Explicit single-profile fields, shared by grammar and post-generation validation."""

import re

import pycountry


def registration_literals(prompt):
    if re.search(r"\b(?:students|élèves|eleves)\b|هنرجوها|شاگردها", prompt, re.I):
        return {}
    result = {}
    patterns = [
        r"(?:called|named)\s+(.+?)(?=\s+(?:for|with|who|on|and|then)\b|[,.;]|$)",
        r"nomm[ée]e?\s+(.+?)(?=\s+(?:pour|avec|qui|et|au|en|puis)\b|[,.;]|$)",
        r"به نام\s+(.+?)\s+(?:برای|ثبت)",
    ]
    for pattern in patterns:
        matches = list(re.finditer(pattern, prompt, re.I))
        if len(matches) == 1:
            result["name"] = matches[0][1].strip()
            break
    normalized = prompt.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789."))
    fees = list(
        re.finditer(
            r"(?:lesson fee|fee per lesson|tarif|prix par cours|شهریه|هزینه هر جلسه|مبلغ هر جلسه)"
            r"\s*(?:of|is|de|est|:)?\s*(\d+(?:[.,]\d+)?)(?:\s*([A-Z]{3}|یورو|دلار)\b)?",
            normalized,
            re.I,
        )
    )
    if len(fees) == 1:
        result["lesson_fee"] = fees[0][1].replace(",", ".")
        unit = fees[0][2]
        unit = {"یورو": "EUR", "دلار": "USD"}.get(unit, (unit or "").upper())
        if unit and pycountry.currencies.get(alpha_3=unit):
            result["fee_currency"] = unit
    instrument = re.search(
        r"(?:for|with|au|en|pour|برای|با ساز)\s+(?:the\s+)?"
        r"(piano|violin|violon|guitar|guitare|cello|flute|flûte|voice|chant|drums|batterie|"
        r"پیانو|گیتار|ویولن|آواز|درامز|فلوت|دف|تار|سه تار)\b",
        prompt,
        re.I,
    )
    if instrument:
        result["instrument"] = instrument[1]
    emails = re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", prompt)
    if len(set(emails)) == 1:
        result["email"] = emails[0]
    phone = re.search(
        r"(?:phone|téléphone|telephone|شماره تماس|تلفن)\s*(?:is|:)?\s*"
        r"(\+?[0-9۰-۹][0-9۰-۹() -]{4,25}[0-9۰-۹])",
        prompt,
        re.I,
    )
    if phone:
        result["phone"] = phone[1].strip()
    duration = re.search(
        r"(?:lesson duration|durée du cours|مدت جلسه)\s*(?:is|de|:)?\s*(\d+)\s*(?:min|دقیقه)",
        normalized,
        re.I,
    )
    if duration:
        result["duration_minutes"] = int(duration[1])
    return result
