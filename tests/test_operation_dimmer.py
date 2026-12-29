"""Moving heads whose dimmer the lighting software controls."""

from dataclasses import replace

from operation import A, B, Make

from halo.core.settings import WashSettings

AIMED = replace(A, external_dimmer=True, settings=WashSettings())


def test_operation_only_aims_and_shows_that_the_light_is_external(make: Make) -> None:
    operator = make(AIMED)
    assert operator.card("A").quick_button.isVisible()  # Takes control as usual.
    operator.card("A").quick_button.click()
    assert not operator.card("A").quick_button.isVisible()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: bool(operator.output.sent))
    assert not operator.card("A").quick_button.isVisible()
    bar = operator.bar()
    assert "lighting software" in bar.brightness_label.text()
    assert not bar.brightness.isEnabled()
    assert bar.percent_label.text() == ""
    assert not bar.settings_button.isEnabled()
    bar.control_button.click()
    operator.wait_for(lambda: operator.output.released == ["A"])
    assert operator.card("A").quick_button.isVisible()
    assert {values.dimmer for _, values in operator.output.sent} == {None}


def test_bar_shows_the_brightness_again_for_another_moving_head(make: Make) -> None:
    operator = make(AIMED, B)
    operator.card("A").select_button.click()
    operator.bar()
    operator.card("B").select_button.click()
    bar = operator.bar()
    assert bar.brightness_label.text() == "Maximum brightness"
    assert bar.brightness.isEnabled() and bar.settings_button.isEnabled()
    assert bar.percent_label.text() == "100 %"


def test_settings_without_effect_cannot_be_opened(make: Make) -> None:
    operator = make(AIMED, B)
    operator.card("B").settings_clicked.emit()
    assert operator.window.wash_panel is not None
    operator.card("A").settings_clicked.emit()
    assert operator.window.wash_panel is None
    assert operator.bar().name_label.text() == "A"


def test_open_settings_close_when_the_dimmer_is_handed_over(make: Make) -> None:
    operator = make(A)
    operator.card("A").settings_clicked.emit()
    assert operator.window.wash_panel is not None
    operator.window.change_config(replace(operator.window.config, heads=(AIMED,)))
    assert operator.window.wash_panel is None
