# Crop damage dataset audit

## Recommendation

Keep the classifier disabled. The best candidate for a later experiment covers visible wheat lodging (plants bent or flattened). It cannot establish the cause, percentage of crop lost, liability or eligibility. This audit used metadata only. No training images, checkpoints or individual identifiers are included in Git.

## Northern India smartphone wheat photographs

International Food Policy Research Institute (IFPRI), Ghent University and University of Manchester (2020). [Crop Monitoring Using Smartphone Based Near-Surface Remote Sensing: Ground Pictures of Wheat and Auxiliary Data from Northern India](https://doi.org/10.7910/DVN/DBAFZY). Harvard Dataverse, V2.

The [repository record and terms](https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/DBAFZY) list unrestricted files and default to [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless a separate license applies. Credit the named creators and publisher, link the dataset and license, and identify changes. For adaptations include the IFPRI statement in section 5 of the repository terms immediately after attribution. Check individual archive notices before future reuse. The following counts are an independent analysis of the metadata. IFPRI has no responsibility for this analysis or interpretation.

### What was checked

Read the public [image statistics table](https://dataverse.harvard.edu/api/access/datafile/3758641) as tab-separated text. The 27,638,051 byte file had SHA-256 digest 612982378a2c9988399e3ea20e2dd9ea133c35743a6ea6a0de8bd285d387c36b.

| Check | Result |
| --- | ---: |
| Rows across all measurements | 60,882 |
| Unique image identifiers across all rows | 20,292 |
| Rows with an explicit lodging label | 7,479 |
| Unique labeled images | 2,491 |
| Images labeled lodging | 181 |
| Images labeled no lodging | 2,310 |
| Labeled farmer identifiers | 52 |
| Farmer identifiers with positive labels | 31 |
| Sites represented in labeled rows | 1 |

Exclude missing lodging labels. Group by image ID and check agreement on farmer and label before counting once. No conflicting pairs were found. Repeated rows would inflate sample size. The field column alone has only two distinct values among labeled rows. There is no assurance of independent farm ownership from this table alone. Other damage columns may describe events associated with a field. Their alignment to a visible symptom on an individual photo needs independent validation.

If training is later authorized, verify image files against the table, check cross-farmer duplicates and keep every farmer entirely within a single partition. Check class balance in each partition. Report per-class recall, precision and confusion counts on untouched farmers. A model always predicting no lodging would already reach about 92.7% accuracy on these labels. Independent sites and local validation are needed for wider use.

## Alternative reviewed

[RealWheat2021, volume 1](https://zenodo.org/records/14183571) lists GPL-3.0-or-later and describes about 230 GB of UAV imagery across 12 volumes. The source uses orthophoto patches and rotated variants. A farm-disjoint split and compatible ground-photo damage labels could not be established. It was excluded from the initial demonstration.
