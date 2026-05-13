from django.db.models import Q

def norm_text(s):
    if not s:
        return ""
    return str(s).strip().replace("\u200f", "").replace("\u200e", "")


def find_matches_for_property(property_obj):
    from .models import PropertyRequest, PropertyMatch

    prop_city     = norm_text(property_obj.city)
    prop_purpose  = norm_text(property_obj.purpose)
    prop_district = norm_text(property_obj.district)
    prop_type     = norm_text(property_obj.property_type)

    # ✅ كل الشروط إلزامية — لو أي واحد ناقص، منكملش
    if not prop_city or not prop_purpose or not prop_district or not prop_type:
        return

    requests = PropertyRequest.objects.filter(
        city__icontains=prop_city,
        purpose__icontains=prop_purpose,
        property_type__icontains=prop_type,   # ✅ دايماً مفلتر
    )

    for req in requests:
        district_value = req.district or ""
        req_districts  = [norm_text(n) for n in district_value.split("-") if n.strip()]

        # ✅ لو الطلب معندوش district، مش هيتطابق
        if not req_districts:
            continue

        is_district_match = any(
            n and (n in prop_district or prop_district in n)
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

    req_city      = norm_text(request_obj.city)
    req_purpose   = norm_text(request_obj.purpose)
    req_type      = norm_text(request_obj.property_type)
    req_districts = [
        norm_text(n) for n in (request_obj.district or "").split("-") if n.strip()
    ]

    # ✅ كل الشروط إلزامية — لو أي واحد ناقص، منكملش
    if not req_city or not req_purpose or not req_type or not req_districts:
        return

    properties = Property.objects.filter(
        city__icontains=req_city,
        purpose__icontains=req_purpose,
        property_type__icontains=req_type,    # ✅ دايماً مفلتر
    )

    for prop in properties:
        prop_district = norm_text(prop.district)

        # ✅ لو العقار معندوش district، مش هيتطابق
        if not prop_district:
            continue

        is_district_match = any(
            n and (n in prop_district or prop_district in n)
            for n in req_districts
        )

        if is_district_match:
            PropertyMatch.objects.get_or_create(
                request=request_obj,
                property=prop,
                defaults={'match_score': 100}
            )