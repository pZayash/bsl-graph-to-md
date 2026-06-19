"""Tests for scheduled job XML parsing (timer → handler edge)."""

from bsl_graph_to_md.emitter import emit_scheduled_job_md
from bsl_graph_to_md.scheduled_job_parser import ScheduledJob, parse_scheduled_job

_MD = "http://v8.1c.ru/8.3/MDClasses"
_V8 = "http://v8.1c.ru/8.1/data/core"


def _write(tmp_path, name, body):
    p = tmp_path / f"{name}.xml"
    p.write_text(body, encoding="utf-8")
    return p


def _syn(text: str) -> str:
    return (
        f"<Synonym xmlns:v8='{_V8}'><v8:item>"
        f"<v8:lang>ru</v8:lang><v8:content>{text}</v8:content>"
        f"</v8:item></Synonym>"
    )


def test_scheduled_job_basic(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <ScheduledJob>
    <Properties>
      <Name>НачислениеБаллов</Name>
      {_syn("Начисление баллов")}
      <MethodName>CommonModule.РаботаСБонусами.НачислитьБаллы</MethodName>
      <Use>false</Use>
      <Predefined>true</Predefined>
    </Properties>
  </ScheduledJob>
</MetaDataObject>"""
    job = parse_scheduled_job(_write(tmp_path, "НачислениеБаллов", xml))
    assert job is not None
    assert job.name == "НачислениеБаллов"
    assert job.synonym == "Начисление баллов"
    assert job.handler_module == "РаботаСБонусами"
    assert job.handler_method == "НачислитьБаллы"
    assert job.use is False
    assert job.predefined is True


def test_scheduled_job_bad_method(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="{_MD}" xmlns:v8="{_V8}">
  <ScheduledJob>
    <Properties>
      <Name>X</Name>
      <MethodName>НеОбщийМодуль.Метод</MethodName>
    </Properties>
  </ScheduledJob>
</MetaDataObject>"""
    assert parse_scheduled_job(_write(tmp_path, "X", xml)) is None


def test_emit_handler_link_gated():
    job = ScheduledJob("J", "", "МодульНет", "Метод", use=True, predefined=False)
    linked = emit_scheduled_job_md("РегламентноеЗадание.J", "x", job, True)
    plain = emit_scheduled_job_md("РегламентноеЗадание.J", "x", job, False)
    assert "[[ОбщийМодуль.МодульНет.Модуль#Метод]]" in linked
    assert "[[" not in plain
    assert "ОбщийМодуль.МодульНет.Модуль#Метод" in plain
