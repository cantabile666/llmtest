# 大模型网页自动评测脚本（连接本地现有Edge浏览器版，支持手动输验证码）
# 适配Microsoft Edge浏览器，新手友好

import pandas as pd
from selenium import webdriver
from selenium.webdriver.edge.options import Options  # 新增：导入Options类
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import os

# ===================== 配置区域（请根据你的实际情况修改）=====================
AI_WEBSITE = "http://aicloud.deeptran.com/chat"  # 你的AI网页URL（需和手动打开的一致）
CSV_FILE = "extracted_evaluation_data_zh(2).csv"  # 你的评测CSV文件名
DEBUG_PORT = "9222"  # 远程调试端口（必须和启动Edge时的端口一致）
INPUT_XPATH = '//*[@id="app-main"]/div[2]/div/div/div/div/div/div/div/div/div/div/div[3]/div[2]/div/div[1]/div[1]/textarea'  # 问题输入框XPath
SUBMIT_XPATH = '//*[@id="app-main"]/div[2]/div/div/div/div/div/div/div/div/div/div/div[3]/div[2]/button'  # 提交按钮XPath
ANSWER_XPATH = '//*[@id="chat-content"]/div[1]/div/div[2]/div/div[1]/div/div/p'  # AI回答区域XPath
WAIT_TIME = 20  # 等待元素加载时间（秒）
SAVE_INTERVAL = 10  # 自动保存间隔
START_INDEX = 0  # 起始问题索引
# ===========================================================================

def main():
    # 初始化浏览器
    print("大模型自动评测程序启动（连接本地现有Edge浏览器）")
    print("==================================================")
    browser = None
    try:
        # 步骤1：连接本地已启动的调试模式Edge浏览器（关键修改：不再启动新浏览器）
        print("\n步骤1：连接本地Edge浏览器（调试模式）...")
        edge_options = Options()
        # 配置连接参数：对应启动Edge时的端口
        edge_options.add_experimental_option("debuggerAddress", f"127.0.0.1:{DEBUG_PORT}")
        # 连接现有浏览器，无需指定msedgedriver路径（自动匹配）
        browser = webdriver.Edge(options=edge_options)
        print("✓ 成功连接到本地Edge浏览器")

        # 步骤2：读取CSV文件（和之前一致，无需修改）
        print("\n步骤2：读取评测数据...")
        df = None
        try:
            df = pd.read_csv(CSV_FILE, encoding="gbk")
            print("✓ 使用GBK编码读取CSV成功")
        except Exception as e1:
            try:
                df = pd.read_csv(CSV_FILE, encoding="utf-8-sig")
                print("✓ 使用UTF-8编码读取CSV成功")
            except Exception as e2:
                raise Exception(f"CSV读取失败：{e1} | {e2}")

        if "Question" not in df.columns:
            raise Exception("✗ CSV缺少『Question』列")
        if "Model_Answer" not in df.columns:
            df["Model_Answer"] = ""
            print("✓ 已添加『Model_Answer』列")

        total_questions = len(df)
        print(f"✓ 共读取到 {total_questions} 个问题")

        # 步骤3：确认已在浏览器中打开AI聊天界面（无需重新打开，因为已手动登录）
        print("\n步骤3：确认AI聊天界面已就绪...")
        # 验证聊天输入框是否存在（确认已成功登录）
        WebDriverWait(browser, WAIT_TIME).until(
            EC.presence_of_element_located((By.XPATH, INPUT_XPATH))
        )
        print("✓ 确认AI聊天界面已就绪（已完成手动登录）")

        # 步骤4：循环处理每个问题（和之前一致，无需修改）
        print("\n步骤4：开始自动处理问题...")
        success_count = 0
        fail_count = 0

        for index in range(START_INDEX, total_questions):
            question = df.loc[index, "Question"]
            if pd.isna(question) or str(question).strip() == "":
                print(f"\n【{index+1}/{total_questions}】问题为空，跳过")
                fail_count += 1
                continue

            try:
                print(f"\n【{index+1}/{total_questions}】正在处理问题：{str(question)[:50]}...")

                # 定位输入框并清空
                input_box = WebDriverWait(browser, WAIT_TIME).until(
                    EC.presence_of_element_located((By.XPATH, INPUT_XPATH))
                )
                input_box.clear()
                time.sleep(1)

                # 输入问题
                input_box.send_keys(str(question))
                print("✓ 问题输入成功")
                time.sleep(2)

                # 点击提交
                submit_btn = WebDriverWait(browser, WAIT_TIME).until(
                    EC.element_to_be_clickable((By.XPATH, SUBMIT_XPATH))
                )
                submit_btn.click()
                print("✓ 提交问题成功，等待回答...")
                time.sleep(3)

                # 获取回答
                answer_element = WebDriverWait(browser, WAIT_TIME).until(
                    EC.presence_of_element_located((By.XPATH, ANSWER_XPATH))
                )
                time.sleep(5)  # 等待回答完整
                ai_answer = answer_element.text.strip()
                print(f"✓ 获取回答成功：{ai_answer[:50]}...")

                # 保存结果
                df.loc[index, "Model_Answer"] = ai_answer
                success_count += 1

                # 自动保存
                if (index + 1) % SAVE_INTERVAL == 0:
                    df.to_csv(CSV_FILE, index=False, encoding="utf-8-sig")
                    print(f"✓ 已保存第 {index+1} 个结果")

                time.sleep(2)

            except Exception as e:
                print(f"✗ 处理失败：{str(e)}")
                fail_count += 1
                continue

        # 步骤5：最终保存
        print("\n步骤5：所有问题处理完毕，最终保存...")
        df.to_csv(CSV_FILE, index=False, encoding="utf-8-sig")
        print("✓ 最终数据保存成功")

        # 统计信息
        print("\n==================================================")
        print(f"评测完成！总问题数：{total_questions}")
        print(f"成功：{success_count} 个，失败：{fail_count} 个")
        print(f"成功率：{success_count / total_questions * 100:.2f}%")
        print("==================================================")

    except Exception as e:
        print(f"\n✗ 程序出错：{str(e)}")
        if 'df' in locals() and df is not None:
            df.to_csv(CSV_FILE, index=False, encoding="utf-8-sig")
            print("✓ 已保存出错前结果")
    finally:
        if browser is not None:
            print("\n提示：已保留本地Edge浏览器窗口（可手动关闭）")
            # 注意：这里不再自动关闭浏览器（因为是你本地的浏览器，避免误关你的数据）
            # browser.quit()  # 注释掉自动关闭命令

if __name__ == "__main__":
    main()