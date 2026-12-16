# Classification metrics

## Accuracy and its limits

Accuracy is the share of predictions that are correct. It misleads on imbalanced data: if 1% of transactions are fraud, a model that never predicts fraud is 99% accurate and useless.

## The confusion matrix

A binary classifier's predictions fall into four groups: true positives (positives correctly caught), false positives (negatives wrongly flagged), true negatives and false negatives (positives missed). Most metrics are built from these counts.

## Precision and recall

Precision is the share of predicted positives that are really positive: of the emails flagged as spam, how many are spam. Recall is the share of real positives that are caught: of all the spam, how much was flagged. Raising the decision threshold usually raises precision and lowers recall; lowering it does the opposite.

Which matters more depends on the cost of each mistake. A cancer screening favors recall, since missing a case is worse than a false alarm; a spam filter favors precision, since losing a real email is worse than seeing some spam.

## F1 score

The F1 score is the harmonic mean of precision and recall. Because the harmonic mean is pulled toward the lower value, F1 is high only when both are high: a model with precision 1.0 and recall 0.1 has an F1 of about 0.18, not 0.55.

## ROC and AUC

The ROC curve plots the true positive rate against the false positive rate across every threshold. AUC, the area under it, summarizes ranking quality in one number: 0.5 is random guessing and 1.0 is perfect. It equals the chance that a random positive is scored higher than a random negative. On heavily imbalanced data, the precision-recall curve is often more informative.
