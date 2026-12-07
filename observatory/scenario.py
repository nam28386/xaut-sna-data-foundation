"""Explicit hypothetical option delta response, isolated from case generation."""

from decimal import Decimal


def conditional_delta(*, contracts, gamma, multiplier, shock, underlying_unit, gamma_unit):
    if underlying_unit!="XAUT" or gamma_unit!="delta_per_xaut_price_point":
        raise ValueError("Đơn vị gamma và tài sản cơ sở chưa được xác minh cho kịch bản.")
    inputs=[Decimal(x) for x in (contracts,gamma,multiplier,shock)]
    if any(not v.is_finite() or abs(v)>Decimal("1000000000") for v in inputs):
        raise ValueError("Giả định số nằm ngoài phạm vi kịch bản.")
    signed,g,m,move=inputs
    if m<=0 or g<0:
        raise ValueError("Multiplier phải dương và gamma tại khoản đầu vào không âm.")
    change=signed*m*g*move
    return {"status":"HYPOTHETICAL_ONLY","assumed_contracts":str(signed),"assumed_gamma":str(g),
            "assumed_multiplier_xaut":str(m),"assumed_price_shock":str(move),
            "local_delta_change_xaut":str(change),"offsetting_delta_change_xaut":str(-change)}
