# Training with gradient descent

## Loss functions

A loss function measures how wrong a model's predictions are, as one number to minimize. Regression usually uses mean squared error, which punishes large errors heavily. Classification usually uses cross-entropy, which punishes confident wrong predictions heavily.

## Gradient descent

Gradient descent minimizes the loss step by step. The gradient says how the loss changes as each weight changes; each step moves the weights a little in the opposite direction, downhill. Backpropagation is the method that computes these gradients efficiently for every weight of a neural network, using the chain rule from the output back to the input.

## Learning rate

The learning rate sets the size of each step. Too high, and training overshoots the minimum and the loss jumps around or diverges; too low, and training is slow and may stall. Schedules often start with a short warmup and then lower the learning rate as training goes on.

## Batches and epochs

Computing the gradient on the whole dataset each step is slow, so training uses mini-batches: small random samples of the data. Stochastic gradient descent with mini-batches gives noisy but cheap steps, and the noise can even help escape poor regions. An epoch is one full pass over the training data. Optimizers such as Adam adapt the step size for each weight and are the usual default.

## Reading loss curves

Plotting training and validation loss over time shows what is happening. Both falling means the model is still learning. Training loss falling while validation loss rises means overfitting, the moment for early stopping. Both staying high means underfitting, or a learning rate that is too low. A loss that suddenly shoots up or becomes NaN often means the learning rate is too high.
