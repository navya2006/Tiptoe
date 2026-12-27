"""Turn a prescription description into generic ingredient names."""
import re

# Products whose description names no ingredient. Hand-written reference list.
BRAND_ONLY = {
    "jolivette": "norethindrone",
    "camila": "norethindrone",
    "errin": "norethindrone",
    "yaz": "drospirenone / ethinyl estradiol",
    "natazia": "dienogest / estradiol valerate",
    "levora": "ethinyl estradiol / levonorgestrel",
    "seasonique": "ethinyl estradiol / levonorgestrel",
    "trinessa": "ethinyl estradiol / norgestimate",
    "ortho tri-cyclen": "ethinyl estradiol / norgestimate",
    "norinyl": "mestranol / norethindrone",
    "estrostep": "ethinyl estradiol / norethindrone",
    "mirena": "levonorgestrel",
    "kyleena": "levonorgestrel",
    "liletta": "levonorgestrel",
    "nuvaring": "ethinyl estradiol / etonogestrel",
    "verzenio": "abemaciclib",
    "glucophage": "metformin",
}
SALTS = {
    "hydrochloride", "hydrocholoride", "hydrobromide", "sodium", "potassium",
    "sulfate", "bitartrate", "maleate", "bromide", "monohydrate", "acetate",
    "succinate",
}
METALS = {"sodium", "potassium", "calcium", "ferrous"}  # "sodium chloride" stays whole
FORM_WORDS = re.compile(
    r"\b(oral|injectable|injection|tablet|capsule|solution|suspension|topical|cream|"
    r"inhaler|inhalant|inhalation|transdermal|patch|system|implant|spray|mucosal|"
    r"chewable|extended|delayed|release|modified|macrocrystals|prefilled|syringe)\b.*$"
)
PREFIX = re.compile(r"^(nda\d+\s+|abuse-deterrent\s+|\d+(\.\d+)?\s*(hr|ml|actuat)\s+)+")


def _ingredient(part: str) -> str:
    part = PREFIX.sub("", part.strip())
    part = re.split(r"\s\d", part)[0]  # cut at the strength
    words = FORM_WORDS.sub("", part).split()
    while len(words) > 1 and words[-1] in SALTS and words[0] not in METALS:
        words.pop()
    return " ".join(words)


def generic_name(description: str) -> str:
    """Ingredients in lower case, sorted, joined with " / "."""
    text = description.lower().strip()
    for brand, ingredients in BRAND_ONLY.items():
        if text.startswith(brand):
            return ingredients
    text = re.sub(r"\[.*?\]", "", text)
    text = re.sub(r"\bvitamin ([a-z]) (\d+)\b", r"vitamin \1\2", text)  # not a strength
    in_brackets = re.match(r"^[a-z]+ \(([a-z ]+)\)$", text)  # "Brand (Generic)"
    if in_brackets:
        text = in_brackets.group(1)
    separator = r"\s+/\s+" if re.search(r"\d", text) else r"\s*/\s*"
    names = {_ingredient(part) for part in re.split(separator, text)}
    return " / ".join(sorted(n for n in names if n))
