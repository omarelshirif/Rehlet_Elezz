from django.db.models import Q
from decimal import Decimal, InvalidOperation

def norm_text(s):
    if not s:
        return ""
    return str(s).strip().replace("\u200f", "").replace("\u200e", "")

def parse_price(price_display):
    """تحويل price_display من نص إلى Decimal للمقارنة الرقمية"""
    try:
        cleaned = str(price_display).replace(",", "").replace(" ", "").strip()
        return Decimal(cleaned)
    except (InvalidOperation, AttributeError, TypeError):
        return None

def find_matches_for_property(property_obj):
    from .models import PropertyRequest, PropertyMatch

    prop_city     = norm_text(property_obj.city)
    prop_purpose  = norm_text(property_obj.purpose)
    prop_district = norm_text(property_obj.district)

    if not prop_city or not prop_purpose:
        return

    # ✅ تحويل price_display لرقم للمقارنة
    prop_price = parse_price(property_obj.price_display)

    # فلترة أولية بالمدينة والغرض
    requests = PropertyRequest.objects.filter(
        city__icontains=prop_city,
        purpose__icontains=prop_purpose
    )

    # ✅ فلترة السعر بعد التحويل
    if prop_price is not None:
        requests = requests.filter(
            Q(min_price__lte=prop_price) | Q(min_price__isnull=True),
            Q(max_price__gte=prop_price) | Q(max_price__isnull=True)
        )

    for req in requests:
        # فلترة الحي
        district_value = req.district if req.district else ""
        req_districts  = [norm_text(n) for n in district_value.split("-")]

        is_district_match = not any(req_districts) or any(
            n and prop_district and (n in prop_district or prop_district in n)
            for n in req_districts
        )

        if is_district_match:
            PropertyMatch.objects.get_or_create(
                request=req,
                property=property_obj,
                defaults={'match_score': 100}
            )

def find_matches_for_request(request_obj):
    from .models import Property, PropertyMatch

    req_city     = norm_text(request_obj.city)
    req_purpose  = norm_text(request_obj.purpose)
    req_district = request_obj.district or ""
    req_districts = [norm_text(n) for n in req_district.split("-")]

    if not req_city or not req_purpose:
        return

    # فلترة أولية بالمدينة والغرض
    properties = Property.objects.filter(
        city__icontains=req_city,
        purpose__icontains=req_purpose
    )

    # ✅ فلترة السعر في Python لأن price_display حقل نصي
    matched_props = []
    for prop in properties:
        prop_price = parse_price(prop.price_display)

        if prop_price is not None:
            if request_obj.max_price and prop_price > request_obj.max_price:
                continue
            if request_obj.min_price and prop_price < request_obj.min_price:
                continue

        # فلترة الحي
        prop_district = norm_text(prop.district)

        is_district_match = not any(req_districts) or any(
            n and prop_district and (n in prop_district or prop_district in n)
            for n in req_districts
        )

        if is_district_match:
            matched_props.append(prop)

    # حفظ المطابقات
    for prop in matched_props:
        PropertyMatch.objects.get_or_create(
            request=request_obj,
            property=prop,
            defaults={'match_score': 100}
        )