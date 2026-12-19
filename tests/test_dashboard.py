from streamlit.testing.v1 import AppTest


def test_dashboard_mumbai_offline_approval_flow() -> None:
    at = AppTest.from_file("../dashboard/app.py", default_timeout=30)
    at.run()
    assert not at.exception

    # Click ACTIVATE SWARM
    activate_btns = [b for b in at.button if "ACTIVATE SWARM" in b.label]
    assert activate_btns
    activate_btns[0].click().run()
    assert not at.exception

    # With empty operator name, APPROVE button must be disabled
    approve_btns = [b for b in at.button if "APPROVE" in b.label]
    assert approve_btns
    assert approve_btns[0].disabled is True

    # Fill operator name, tick checkbox, click APPROVE
    op_inputs = [t for t in at.text_input if "Operator name" in t.label]
    assert op_inputs
    op_inputs[0].set_value("Commander Patel").run()

    assert at.checkbox
    at.checkbox[0].check().run()

    approve_btns = [b for b in at.button if "APPROVE" in b.label]
    assert approve_btns
    assert approve_btns[0].disabled is False
    approve_btns[0].click().run()
    assert not at.exception

    # Approval record must be in swarm_out
    swarm_out = at.session_state["swarm_out"]
    assert swarm_out is not None
    assert swarm_out.get("approval", {}).get("operator") == "Commander Patel"
    assert swarm_out.get("approval", {}).get("decision") == "approved"
