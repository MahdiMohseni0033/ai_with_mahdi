# System information

- Access the cluster and current directory with:
```bash
srun --jobid=8975508 --overlap --pty /bin/bash
```
This cluster has access to AMD MI300XI GPUs, and the Qwen3.6 model is running with:
```bash
# in one terminal
ollama serve

# in another terminal 
ollama run qwen3.6:latest
```

