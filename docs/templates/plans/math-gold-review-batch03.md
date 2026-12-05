# DATA-05 — batch03 từ844 gold chưa rà

- Run `142549-300382-math-gold-batch03`,tuần01;coordinator tự thực hiện,không delegate. Input `135849-968031-math-gold-batch02`,datasetSHA `08204a585d1c6bad8af1fea54aa136d080a826eae5691a140043f01568c142b7`.
- Batch28 mới,mỗi cặp4level×7topic một ID;seed2026113007,split_offset2 được chọn từ metadata trước xem đề/gold. Hai lịchoffset0/1 thiếu strata,offset2 đầy đủ. Splittrain/val/test9/9/10.
- Loại56 ID đã rà theo review_status vàID1161 đã thấy gold trongsetup cũ. Mẫu gốc not_reviewed;chegold/explanation/raw,lưu lời giải/hash trước đối chiếu. Không chọn theo độdễ/gold,không fallbackngầm.
- Tiếp tục local trên`data/math-gold-batch02`;giữ toàn bộ thay đổi batch02,chưa commit/push/merge. PR#3đãMERGED là mốc trước batch02/03.

|Bước|Tiêu chí|Trạng thái|
|---|---|---|
|1|Pin input/hash/baseline/strata vàchọn28ID mới|DONE|
|2|Giải trướcgold,đóngbăng lời giải;đối chiếu cóevidence|DONE|
|3|Quyếtđịnhhash/ID;build vàverify versionriêng|DONE|
|4|Notebook08 cleanRunAll/visualQA,kiểm phùhợp,hash/link/Git/report/templates|DONE|

DATA-05 project vẫnPARTIAL;self-review không thayreview độc lập. Không model/API/Ollama/nhãn routing. Code/test không đổi thì không lặp suite354đãpass;kiểmnotebook/data vàhash riêng.

## Mở rộng từ finding thực

Câu627 thiếu ràngbuộcduynhất cầnquarantine;giữgold92. Câu842sửadấumiềnexplanation. Bổsung1replacementcùngL5/precalculus từpool147deferredđểgiữMATH900chọn;dịch/goldreviewcóseal/hashriêng,khôngtínhchungmẫungẫunhiên28. Buildnốihai bundletranslation900+1bằnghàmnativehiệncó,giữbundlecũbyte-for-byte.

## Kết quả hữu hạn

Batch03 DONE:coverage28 gồm27confirmed/1unresolved;targetedreplacement1 confirmed riêng. SelectedMATH84/900,còn816;1quarantine ngoài selected. 0đổigold,1explanationfix,registry220;version`142549-300382-math-gold-batch03`đủ2996/MATH900,1IDra/1vào,37IDchungđổisplit. Notebook08 cleanRunAll/visualQA/nativeverify29case/hash/link/Git PASS. 354testbatch02reuse vìcorecode/testgiữhash,khôngrerun. [Handoff](../../../data/processed/audits/2026-11-30/142549-300382-math-gold-batch03/handoff-checks.json) · [Report](../../2026-11-30/reports/142549-300382-math-gold-batch03.md). DATA-05 vẫnPARTIAL vàreview độc lập chưa có;batchtiếp cần lịchstrata explicit,cả3cyclicoffsetđãthiếumẫu.
