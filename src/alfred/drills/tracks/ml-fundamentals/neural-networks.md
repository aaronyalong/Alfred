# Neural networks

## Neurons and layers

A neural network is built from layers of units. Each unit computes a weighted sum of its inputs plus a bias, then applies an activation function. Stacking layers lets the network build complex features out of simpler ones learned in earlier layers.

## Activation functions

Without a nonlinear activation, any stack of layers collapses into a single linear function, so depth would add nothing. ReLU, which outputs the input if positive and zero otherwise, is the common default for hidden layers because it is cheap and trains well. The output layer depends on the task: sigmoid for a single probability, softmax for a probability distribution over several classes.

## Vanishing and exploding gradients

In deep networks, gradients are multiplied layer by layer during backpropagation. If they shrink at each layer, early layers barely learn: vanishing gradients. If they grow, training becomes unstable: exploding gradients. ReLU activations, careful weight initialization, normalization layers and residual connections, which let gradients skip layers, keep deep networks trainable. Gradient clipping limits exploding gradients.

## Normalization and dropout

Batch normalization and layer normalization rescale each layer's activations to a stable range, which speeds up and stabilizes training. Dropout randomly switches off a fraction of units during training so the network can't rely on any one of them, which reduces overfitting; it is turned off at inference.

## Architectures

Convolutional networks (CNNs) slide small filters over images, reusing the same weights at every position, which suits data where patterns can appear anywhere. Recurrent networks (RNNs) process sequences one step at a time, carrying a hidden state, but struggle with long-range dependencies and can't be parallelized across a sequence. Transformers replaced RNNs for most sequence tasks.
