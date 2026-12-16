# Data pitfalls

## Train, validation and test splits

Data is split into three sets: training to fit the model, validation to choose settings and models, and test to estimate final performance once. Using the test set to make decisions, even by comparing many models on it, makes its score optimistic, because the choices have been fitted to it.

## Data leakage

Leakage happens when information that wouldn't be available at prediction time gets into training. Examples are a feature computed from the target, such as a "refund issued" column when predicting fraud, or statistics such as the mean for normalization computed on the whole dataset before splitting. Leakage makes offline results look excellent and then fail in production.

## Splitting by time and by group

When data has an order in time, a random split lets the model learn from the future to predict the past. Forecasting models should train on earlier data and validate on later data. Likewise, when several rows come from the same user or patient, all of them should be on the same side of the split, or the model can score well by recognizing the individual.

## Class imbalance

When one class is rare, a model can ignore it and still score well on accuracy. Remedies include weighting the rare class more in the loss, resampling to oversample the rare class or undersample the common one, choosing the decision threshold deliberately, and measuring with precision, recall or the precision-recall curve rather than accuracy.

## Distribution shift

A model assumes new data looks like its training data. When the inputs change, such as new products or a new user population, or the relationship between inputs and outputs changes, performance drops silently. Monitoring the inputs and the model's outputs in production, and retraining on recent data, catch and correct the drift.
