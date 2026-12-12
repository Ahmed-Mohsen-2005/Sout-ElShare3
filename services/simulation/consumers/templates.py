"""Rule-based Egyptian Arabic wording (explanation layer without an LLM, blueprint 10.1 layer 6).

Templates only put the computed result into words: the decision, the main objection or motivation and
persona facts. They never add a number that is not a persona fact or an offer term.
"""
OBJECTIONS = {
    "price_too_high": "السعر غالي",
    "cheaper_alternative": "فيه بديل أرخص",
    "tight_budget": "الميزانية مش مستحملة",
    "no_internet": "مش بيستخدم نت/أبلكيشن",
    "not_relevant": "مش محتاجه",
    "trust_quality": "مش واثق في الجودة",
    "access": "صعب يوصله / مش متاح عنده",
    "none": "مفيش اعتراض",
}
MOTIVATIONS = {
    "convenience": "مريح وبيوفر مشوار",
    "saves_money": "بيوفر فلوس",
    "household_needs": "محتاجينه في البيت",
    "quality": "جودة كويسة",
    "trusted_brand": "اسم معروف وموثوق",
    "time_saving": "بيوفر وقت",
    "promotion": "فيه عرض/خصم",
    "relevant_need": "محتاجه فعلاً",
    "appealing_message": "الإعلان عاجبني",
}
INFO_NEEDS = {
    "quality_proof": "عايز يشوف تقييمات أو تجربة حد يعرفه",
    "return_policy": "عايز يعرف ينفع يرجّع ولا لأ",
    "delivery_time": "عايز يعرف التوصيل بياخد قد إيه",
    "total_cost": "عايز يعرف التكلفة كلها بالتوصيل",
    "comparison_with_current": "عايز يقارن باللي بيستخدمه دلوقتي",
    "ordering_help": "محتاج حد يساعده يطلب",
    "clearer_message": "الرسالة مش واضحة كفاية",
}
UNIT_AR = {"per_purchase": "للمرة", "per_month": "في الشهر", "one_time": "مرة واحدة"}


def first_reason(p, brief, ev, rng):
    """One or two sentences for a first reaction, from the evaluation `ev` of behaviour model 2."""
    prod, price, unit = brief["product"], brief["price"], UNIT_AR[brief["unit"]]
    n, budget, place = p["hh_size"], p["cat_budget"], p["place"]
    f = p["gender"] == "female"
    g = lambda m, fm: fm if f else m
    pick = lambda *xs: xs[rng.randrange(len(xs))]
    pr = f"{price:g} جنيه {unit}"
    tag = ev["objection"]
    if tag == "no_internet":
        return pick("أنا مش بستخدم النت ولا الأبلكيشنات، فمش هعرف أستخدم الحاجة دي أصلاً.",
                    "معنديش نت على الموبايل، ولادي هم اللي بيعرفوا في الحاجات دي.")
    if tag == "tight_budget":
        return pick(f"إحنا {n} أفراد والشهر بيخلص قبل الفلوس، مش وقته أدفع {pr} في {prod}.",
                    f"كل جنيه محسوب عندنا، {pr} كتير على ميزانيتنا دلوقتي.")
    if tag == "price_too_high":
        return pick(f"{prod} فكرة حلوة بس {pr} غالي، لو السعر أقل شوية أجرب.",
                    f"مش هدفع {pr}، ممكن أجرب لو فيه عرض أو خصم أول مرة.")
    if tag == "cheaper_alternative":
        ref = brief.get("competitor_price") or brief.get("reference_price")
        if ref is not None:
            return pick(f"أنا بلاقي بديل بـ{ref:g} جنيه، ليه أدفع {price:g}؟",
                        f"اللي بستخدمه دلوقتي أرخص، {prod} لازم يقدم حاجة زيادة عشان أغير.")
        return f"اللي بستخدمه دلوقتي أرخص، {prod} لازم يقدم حاجة زيادة عشان أغير."
    if tag == "not_relevant":
        return pick(f"بصراحة {prod} مش حاجة {g('محتاجها', 'محتاجاها')} دلوقتي.",
                    f"ظروفي مختلفة، {prod} مش في دماغي خالص.")
    if tag == "access":
        return pick(f"إحنا في {place}، مش {g('متأكد', 'متأكدة')} إن {prod} هيوصل لحد عندنا أو متاح قريب مننا.",
                    f"الحاجات دي بتبقى في المدينة، عندنا في {place} صعب.")
    if tag == "trust_quality":
        return pick(f"مش {g('واثق', 'واثقة')} في الجودة لسه، لازم حد أعرفه يجربه الأول.",
                    f"جربت حاجات جديدة قبل كده وطلعت مش زي الإعلان، {g('محتاج', 'محتاجة')} أتأكد.")
    mot = ev["motivations"][0] if ev["motivations"] else None
    if mot == "promotion":
        return pick(f"طالما فيه خصم، {prod} بـ{pr} يستاهل أجربه.", f"العرض ده حلو، هجرب {prod} وأشوف.")
    if mot == "saves_money":
        return pick(f"{prod} بـ{pr} أرخص من اللي بجيبه دلوقتي، يبقى أوفر لينا.",
                    f"لو فعلاً هيوفر عليا، {pr} سعر معقول.")
    if mot == "trusted_brand":
        return pick(f"الاسم ده معروف وبثق فيه، فـ{prod} بـ{pr} مش هخسر فيه.", f"عارفين الماركة دي، يبقى أجرب {prod}.")
    if mot == "quality" and ev["intent"] >= 4:
        return pick(f"شكل الجودة كويسة، و{pr} يستاهل لو طلع زي ما بيقولوا.", f"أنا بدور على الجودة، و{prod} شكله كويس.")
    if p["employed"]:  # time pressure follows from work, for any gender (bias audit B-05)
        return pick(f"أنا {g('شغال', 'شغالة')} ووقتي ضيق، {prod} بـ{pr} هيوفر عليا وقت ومجهود.",
                    f"برجع من الشغل متأخر، فـ{prod} يستاهل {pr}.")
    if n >= 5:
        return pick(f"إحنا {n} أفراد، {prod} هيفرق معانا و{pr} معقول.",
                    f"البيت كبير والمصاريف كتير، بس {prod} بـ{pr} يستاهل التجربة.")
    return pick(f"{pr} سعر معقول لـ{prod}، أكيد هجرب.",
                f"شكله مفيد، و{pr} في حدود ميزانيتي ({budget:,} جنيه في الشهر للحاجات دي).")


def change_reason(prev, final_intent, heard, rng, cause=None):
    """Why an agent's intent changed after word of mouth. `heard` are the messages that moved it, strongest first;
    `cause` is the attributed cause from the social update rule."""
    if final_intent == prev["intent"]:
        return prev["reason"]
    if not heard and cause and cause.startswith("household"):
        return (rng.choice(["اتكلمت مع أهل البيت، وشايفين إنها ممكن تنفعنا.", "قعدنا نتكلم في البيت، ويمكن نجربها."])
                if final_intent > prev["intent"] else
                rng.choice(["اتكلمت مع أهل البيت، وشايفين إن مش وقتها دلوقتي.", "في البيت قالولي نأجلها شوية."]))
    if not heard:  # moved by its own reconsideration (anchoring to its first view or model noise), not by anyone
        return (rng.choice(["فكرت فيها تاني، ممكن أجربها لو جت فرصة.", "رجعت أفكر، يمكن تستاهل التجربة."])
                if final_intent > prev["intent"] else
                rng.choice(["فكرت فيها تاني، مش متأكد إنها تستاهل.", "لما فكرت أكتر، لقيت إني مش محتاجها قوي."]))
    m = heard[0]
    first, fm = m["name"].split()[0], m.get("gender") == "female"
    if final_intent > prev["intent"]:
        return rng.choice([f"{first} {'قالتلي إنها ناوية تجربه' if fm else 'قالي إنه ناوي يجربه'}، فممكن أجربه أنا كمان.",
                           f"{first} {'بتقول' if fm else 'بيقول'} إنه يستاهل، خلاني أفكر فيه بجد."])
    snip = m["reason"] if len(m["reason"]) <= 80 else m["reason"][:78] + "..."
    return f"{first} {'قالتلي' if fm else 'قالي'}: «{snip}» وده خلاني أتردد أكتر."
