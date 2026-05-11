from django.db.models import Q

def norm_text(s):
    """ تنظيف النصوص كما في ملفك الأصلي """
    if not s:
        return ""
    return str(s).strip().replace("\u200f", "").replace("\u200e", "")

def find_matches_for_property(property_obj):
    from .models import PropertyRequest, PropertyMatch
    
    # 1. تنظيف بيانات العقار
    prop_city = norm_text(property_obj.city)
    prop_purpose = norm_text(property_obj.contract_type)
    prop_district = norm_text(property_obj.district)
    prop_type = norm_text(property_obj.title) # أو الحقل المناسب لنوع العقار

    if not prop_city or not prop_purpose:
        return

    # 2. فلترة أولية بالمدينة والغرض والسعر
    requests = PropertyRequest.objects.filter(
        city__icontains=prop_city,
        purpose__icontains=prop_purpose
    ).filter(
        Q(min_price__lte=property_obj.price) | Q(min_price__isnull=True),
        Q(max_price__gte=property_obj.price) | Q(max_price__isnull=True)
    )

    # 3. الفلترة بالحي (التزام بمنطق ملفك)
    for req in requests:
        district_value = req.district if req.district else ""
        req_districts = [norm_text(n) for n in district_value.split("-")]
        
        # البحث عن تطابق الحي
        is_district_match = False
        for n in req_districts:
            if n and prop_district and (n in prop_district or prop_district in n):
                is_district_match = True
                break
        
        if is_district_match:
            PropertyMatch.objects.get_or_create(request=req, property=property_obj)

def find_matches_for_request(request_obj):
    from .models import Property, PropertyMatch
    
    req_city = norm_text(request_obj.city)
    req_purpose = norm_text(request_obj.purpose)
    req_districts = [norm_text(n) for n in request_obj.district.split("-")]

    if not req_city or not req_purpose:
        return

    # فلترة أولية للعقارات
    properties = Property.objects.filter(
        city__icontains=req_city,
        contract_type__icontains=req_purpose
    )

    if request_obj.max_price:
        properties = properties.filter(price__lte=request_obj.max_price)
    if request_obj.min_price:
        properties = properties.filter(price__gte=request_obj.min_price)

    # الفلترة بالحي
    for prop in properties:
        prop_district = norm_text(prop.district)
        
        is_district_match = False
        for n in req_districts:
            if n and prop_district and (n in prop_district or prop_district in n):
                is_district_match = True
                break
        
        if is_district_match:
            PropertyMatch.objects.get_or_create(request=request_obj, property=prop)