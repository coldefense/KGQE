import json
import requests  # 如果您使用的是 REST API 进行调用

# ------------------------------------------------------------------------------------
#         3秒步接入 DMXAPI ：  修改 Key 和 Base url (https://www.dmxapi.com)
# ------------------------------------------------------------------------------------
url = "https://www.dmxapi.com/v1/chat/completions"   # 这里不要用 openai base url，需要改成DMXAPI的中转 https://www.dmxapi.com ，下面是已经改好的。【无需动】

headers = {
    'Accept': 'application/json',
    'Authorization': 'sk-RHFBjVgsWV4klRV2yYIVtX8TNnVsb6we8Phj9LG2AVXwnWrv', # 这里放你的 DMXapi key
    'User-Agent': 'DMXAPI/1.0.0 (https://www.dmxapi.com)', 
    'Content-Type': 'application/json'
}

def chat(prompt):
    payload = json.dumps({
        "model": "gemini-2.0-flash",  # 这里是你需要访问的模型，改成上面你需要测试的模型名称就可以了。
        "messages": [
            {
                "role": "system",
                "content": "You are a helpful assistant."
            },
            {
                "role": "user",
                "content": f'''{prompt}''' #这里传入Prompt
            }
        ]})

    response = requests.request("POST", url, headers=headers, data=payload) #这里是请求数据

    # 解析 JSON 字符串为 Python 对象（字典）
    resp_data = json.loads(response.text)

    # 提取 AI 生成的回答内容
    ai_response = resp_data['choices'][0]['message']['content']
    # entry["response"] = ai_response
    return ai_response
def format_dialogue_history(history):
    """格式化对话历史为 messages 列表"""
    messages = []
    for entry in history:
        messages.append({"role": "user", "content": entry["doctor"]})
        messages.append({"role": "system", "content": entry["patient"]})
    return messages
def dia_chat(doctor_question, system_prompt, chat_history):

    # 构建 messages 列表
    messages = [{"role": "system", "content": system_prompt}] + format_dialogue_history(chat_history) + [{"role": "user", "content": doctor_question}]

    # 构建 API 请求 payload
    payload = json.dumps({
        "model": "qwen3-235b-a22b",
        "messages": messages
    })

    # 发送 API 请求
    response = requests.request("POST", url, headers=headers, data=payload)

    # 解析响应
    resp_data = json.loads(response.text)
    ai_response = resp_data['choices'][0]['message']['content']

    return ai_response
    
"""
from transformers import AutoModelForCausalLM, AutoTokenizer, AutoModelForSequenceClassification
import torch
import os
os.environ["CUDA_VISIBLE_DEVICES"] = "1"
def load_model(model_path):
    #device = "cuda:0"  # 将模型加载到指定GPU 上
    
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype="auto",
        device_map="auto",
        #device_map={"": "cuda:6"} # 指定模型加载到 GPU 上
    )
    tokenizer = AutoTokenizer.from_pretrained(model_path)#加载分词器
    return tokenizer, model  

# 模型交互。
def chat(device, tokenizer, model, prompt):
    messages = (
        {"role": "system", "content": ""},
        {"role": "user", "content": prompt}
    )
    # 使用分词器的 apply_chat_template 方法将消息格式化为模型可理解的输入格式
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    model_inputs = tokenizer((text), return_tensors="pt").to(device)    #pt为pytorch张量格式
    #生成模型输出
    generated_ids = model.generate(
        model_inputs.input_ids,
        max_new_tokens=8000,
        #temperature=1.3  # 设置温度参数
    )
    # 由于模型输出包括输入模型，这里切去输入部分
    generated_ids = (output_ids[len(input_ids):] for input_ids, output_ids in zip(model_inputs.input_ids, generated_ids))
    # 将模型输出解码为文本
    response = tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]
    return response


# from vllm import LLM, SamplingParams
# from transformers import AutoTokenizer
# import os

# # 设置 CUDA 可见设备
# os.environ["CUDA_VISIBLE_DEVICES"] = "1"

# def load_model(model_path):
#     # 加载分词器（与 Hugging Face 兼容）
#     tokenizer = AutoTokenizer.from_pretrained(model_path)
    
#     # 使用 vLLM 加载模型
#     model = LLM(model=model_path)
    
#     return tokenizer, model

# # 模型交互
# def chat_qwen(tokenizer, model, prompt):
#     # 准备消息
#     messages = [
#         {"role": "system", "content": ""},
#         {"role": "user", "content": prompt}
#     ]
    
#     # 使用分词器的 apply_chat_template 方法将消息格式化为模型可理解的输入格式
#     text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    
#     # 设置生成参数
#     sampling_params = SamplingParams(
#         temperature=0.7,  # 温度参数
#         max_tokens=3000  # 最大生成 token 数
#     )
    
#     # 使用 vLLM 进行推理
#     outputs = model.generate([text], sampling_params)
    
#     # 提取生成的文本
#     response = outputs[0].outputs[0].text
    
#     return response"""