import hashlib
import hmac
import re


def verified_phone(payload, sender_id, token):
    """Return a phone from a verified own contact, or None."""
    if not isinstance(payload, dict) or not isinstance(token, str) or not token:
        return None
    if type(sender_id) is not int or not 0 < sender_id <= 2**63 - 1:
        return None

    vcf = payload.get("vcf_info")
    signature = payload.get("hash")
    if not isinstance(vcf, str) or not isinstance(signature, str):
        return None
    if not re.fullmatch(r"[0-9a-fA-F]{64}", signature):
        return None

    # JSON decoding has already converted escaped CRLF to actual line breaks.
    # Do not change the VCF before computing the HMAC.
    expected = hmac.new(
        token.encode("utf-8"), vcf.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature.lower()):
        return None

    # Fail closed until live testing confirms the optional max_info field.
    info = payload.get("max_info")
    if not isinstance(info, dict):
        return None
    if type(info.get("user_id")) is not int or info["user_id"] != sender_id:
        return None

    lines = vcf.splitlines()
    if not lines or lines[0].upper() != "BEGIN:VCARD" or lines[-1].upper() != "END:VCARD":
        return None
    if sum(line.upper() == "BEGIN:VCARD" for line in lines) != 1:
        return None
    if sum(line.upper() == "END:VCARD" for line in lines) != 1:
        return None
    # The documented MAX format uses a single TEL property.
    phones = []
    for line in lines[1:-1]:
        if line.startswith((" ", "\t")):
            return None  # Folded vCards are not supported by this first parser.
        match = re.fullmatch(r"TEL(?:;[^:]*)?:(.*)", line, re.IGNORECASE)
        if match:
            phones.append(match.group(1))
    if len(phones) != 1 or not re.fullmatch(r"\+?[0-9 ()-]+", phones[0]):
        return None
    return phones[0]
