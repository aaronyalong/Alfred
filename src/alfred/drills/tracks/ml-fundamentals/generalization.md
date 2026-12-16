# Overfitting and generalization

## Generalization

A model is useful only if it does well on data it hasn't seen. Generalization is how well performance on training data carries over to new data from the same source. That is why models are judged on a held-out test set rather than on the data they were trained on.

## Overfitting and underfitting

An overfit model has learned the training data too closely, including its noise: training error is low but error on new data is much higher. An underfit model is too simple to capture the real pattern, so error is high on both training and new data. The gap between training and validation error is the main sign of overfitting.

## Bias and variance

Bias is error from a model's assumptions being too simple, such as fitting a straight line to a curve; high bias causes underfitting. Variance is error from a model being too sensitive to the particular training set, so it would change a lot if trained on different samples; high variance causes overfitting. Making a model more flexible usually lowers bias and raises variance, which is the bias-variance tradeoff.

## Fighting overfitting

More training data is the most reliable fix for overfitting. Others are regularization, which penalizes large weights (L2) or pushes many weights to zero (L1); dropout, which randomly switches off units during training; early stopping, which stops training when validation error starts rising; and a simpler model. Underfitting calls for the opposite: a more flexible model, better features or longer training.

## Cross-validation

With little data, a single validation split gives a noisy estimate. K-fold cross-validation splits the data into k parts, trains k times, each time holding out a different part for validation, and averages the results. It uses all the data for both training and validation, at the cost of training k times.
