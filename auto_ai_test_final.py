# 大模型网页自动评测脚本（支持同一容器区分用户/AI消息）
# 适配Microsoft Edge浏览器，新手友好

import pandas as pd
from selenium import webdriver
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys  # 新增：用于模拟键盘按键
import time
import os
import traceback

# ===================== 配置区域（请根据你的实际情况修改）=====================
AI_WEBSITE = "https://xinlun.fastersoft.com.cn"  # 你的AI网页URL
CSV_FILE = "evaluation_dataset_part1.csv"  # 你的评测CSV文件名
DEBUG_PORT = "9222"  # 远程调试端口（和启动Edge时一致）
INPUT_XPATH = '/html/body/div/div/div[2]/div/div/div[2]/div[3]/textarea'  # 问题输入框XPath
SUBMIT_XPATH = '/html/body/div/div/div[2]/div/div/div[2]/div[3]/div[1]/div[3]'  # 提交按钮XPath
WAIT_TIME = 20  # 等待元素加载时间（秒）
SAVE_INTERVAL = 10  # 自动保存间隔
START_INDEX = 0  # 起始问题索引
RETRY_COUNT = 2  # 元素操作失败时重试次数
CONTENT_WAIT_MAX = 60  # 等待AI回答内容生成的最大时间（秒）
CONTENT_CHECK_INTERVAL = 2  # 内容检测间隔（秒）
# 对话相关配置（核心改进：区分用户/AI消息）
ANSWER_CONTAINER_XPATH = '/html/body/div/div/div[2]/div/div/div[2]/div[2]/div[2]/div/div[1]/div'  # 对话总容器（问题+AI回答都在这）

# 选择你对应的区分方式，注释掉其他两种，修改对应配置
#DISTINCT_TYPE = "POSITION"  # 可选值：CLASS（类名区分）、ATTRIBUTE（属性区分）、POSITION（位置区分）

# 1. 类名区分配置（若DISTINCT_TYPE="CLASS"，修改以下两行）
#AI_MESSAGE_CLASS = "ai-response"  # AI回答的类名（如ai-message、assistant-content等）
#USER_MESSAGE_CLASS = "user-question"  # 用户问题的类名（可留空，仅用AI类名过滤即可）

# 2. 属性区分配置（若DISTINCT_TYPE="ATTRIBUTE"，修改以下三行）
#ATTRIBUTE_NAME = "data-role"  # 区分属性名（如data-role、role、data-type）
#AI_ATTRIBUTE_VALUE = "assistant"  # AI回答的属性值（如assistant、ai、robot）
#USER_ATTRIBUTE_VALUE = "user"  # 用户问题的属性值（如user、human）

# 3. 位置区分配置（若DISTINCT_TYPE="POSITION"，无需额外修改，默认偶数位为AI回答）

# ===========================================================================
# 新增：获取元素完整XPath的函数
def get_element_full_xpath(element):
    """获取元素的完整XPath路径"""
    xpath = []
    while element is not None:
        # 获取当前元素标签名
        tag_name = element.tag_name
        if tag_name == 'html':
            xpath.append(tag_name)
            break
            
        # 计算当前元素在同级中的索引
        siblings = element.find_elements(By.XPATH, './preceding-sibling::*')
        index = len(siblings) + 1
        xpath.append(f"{tag_name}[{index}]")
        
        # 移动到父元素
        try:
            element = element.find_element(By.XPATH, './parent::*')
        except:
            break
    # 反转路径并拼接
    return '/' + '/'.join(reversed(xpath))

def get_latest_ai_answer(browser):
    """
    获取最新的AI回答（完整功能版）
    修复：StaleElementReferenceException 过时元素引用异常
    适配：新AI模型（最后一个div=最新回答，无需偶数筛选）
    特性：保留完整回答文本、自带重试机制、完整调试信息
    """
    try:
        # 1. 等待对话容器加载（确保容器有效，避免初始引用失效）
        print("等待对话容器加载...")
        answer_container = WebDriverWait(browser, WAIT_TIME).until(
            EC.presence_of_element_located((By.XPATH, ANSWER_CONTAINER_XPATH))
        )

        # 2. 针对Stale异常的重试机制（最多3次，每次重新获取元素）
        max_retry = 3
        for retry in range(max_retry):
            try:
                # 每次重试都重新获取所有直接子div（避免旧引用失效）
                all_child_divs = answer_container.find_elements(By.XPATH, './div')
                if not all_child_divs:
                    raise Exception("对话容器内未找到任何直接子div，请检查容器XPath")

                # 获取最新div的序号（1开始，即最大索引）
                latest_div_index = len(all_child_divs)
                print(f"调试：最新AI外层div序号（1开始）：{latest_div_index}")

                # 关键：直接通过XPath定位最新div（不使用列表引用，彻底避免stale风险）
                latest_ai_outer_div_xpath = f'./div[{latest_div_index}]'
                latest_ai_outer_div = WebDriverWait(answer_container, WAIT_TIME).until(
                    EC.presence_of_element_located((By.XPATH, latest_ai_outer_div_xpath))
                )

                # 3. 等待p标签加载（延长等待时间，确保内容完全渲染）
                target_p_xpath = './/div[2]/div[1]/p'  # 你的p标签相对路径，可根据实际调整
                # 延长等待时间至2倍WAIT_TIME，同时确保元素存在
                target_p_elem = WebDriverWait(latest_ai_outer_div, WAIT_TIME * 2).until(
                    EC.presence_of_element_located((By.XPATH, target_p_xpath))
                )
                # ============= 新增：内容生成等待逻辑 =============
                print(f"开始等待AI回答内容生成（最长{CONTENT_WAIT_MAX}秒）...")
                start_time = time.time()
                ai_answer_full = ""
                while True:
                    # 每次循环都重新获取文本（避免内容未更新）
                    ai_answer_full = target_p_elem.text.strip()
                    
                    # 若内容非空，跳出循环
                    if ai_answer_full:
                        print(f"检测到有效内容，等待结束（耗时{time.time()-start_time:.1f}秒）")
                        break
                    
                    # 若超时仍为空，抛出异常
                    if time.time() - start_time >= CONTENT_WAIT_MAX:
                        raise Exception(f"等待{CONTENT_WAIT_MAX}秒后，AI回答内容仍为空")
                    
                    # 未超时则等待间隔后重试
                    time.sleep(CONTENT_CHECK_INTERVAL)
                # ==================================================

                # 4. 提取完整文本（不做任何额外处理，移除了目标值提取逻辑）
                ai_answer_full = target_p_elem.text.strip()
                if not ai_answer_full:
                    raise Exception("获取到的AI回答为空，可能未完全生成")

                # 打印成功信息（截断仅为控制台美观，实际返回完整文本）
                print(f"✓ 获取最新AI回答成功：{ai_answer_full[:50]}...")
                return ai_answer_full

            except Exception as e:
                # 仅针对stale element错误进行重试
                if "stale element" in str(e).lower() and retry < max_retry - 1:
                    print(f"检测到元素过时，第{retry+1}次重试获取...")
                    time.sleep(2)  # 等待页面稳定后再重试
                    continue
                else:
                    # 非stale错误或重试耗尽，先打印调试XPath，再抛出异常
                    try:
                        # 获取容器和最新div的完整XPath（用于调试）
                        container_full_xpath = get_element_full_xpath(answer_container)
                        # 尝试重新获取最新div的完整XPath（避免引用失效）
                        temp_all_child_divs = answer_container.find_elements(By.XPATH, './div')
                        if temp_all_child_divs:
                            temp_latest_div = WebDriverWait(answer_container, WAIT_TIME).until(
                                EC.presence_of_element_located((By.XPATH, f'./div[{len(temp_all_child_divs)}]'))
                            )
                            ai_outer_full_xpath = get_element_full_xpath(temp_latest_div)
                        else:
                            ai_outer_full_xpath = "无法获取：无可用子div"
                        # 拼接预期p标签完整XPath
                        full_p_xpath = f"{ai_outer_full_xpath}/{target_p_xpath[2:]}"
                        print(f"提示：对话容器完整XPath: {container_full_xpath}")
                        print(f"提示：最新AI外层div完整XPath: {ai_outer_full_xpath}")
                        print(f"提示：预期p标签完整XPath: {full_p_xpath}")
                    except Exception as xpath_err:
                        print(f"获取调试XPath失败：{str(xpath_err)}")
                    raise e  # 抛出原始异常

        # 重试耗尽仍失败
        raise Exception(f"超过最大重试次数（{max_retry}次），仍无法获取有效AI回答元素")

    except Exception as e:
        raise Exception(f"获取最新AI回答失败：{str(e)}")

def save_csv_safely(df, file_path):
    """安全保存CSV文件（处理权限问题）"""
    max_retries = 3
    retry_delay = 2
    for attempt in range(max_retries):
        try:
            df.to_csv(file_path, index=False, encoding="utf-8-sig")
            print(f"✓ CSV文件保存成功（第{attempt+1}次尝试）")
            return True
        except PermissionError as e:
            if attempt < max_retries - 1:
                print(f"✗ 第{attempt+1}次保存失败：文件被占用，{retry_delay}秒后重试...")
                time.sleep(retry_delay)
            else:
                raise Exception(f"✗ CSV保存失败（已重试{max_retries}次）：请关闭Excel/WPS/记事本等占用程序")
        except Exception as e:
            raise Exception(f"✗ CSV保存失败：{str(e)}")
    return False

def main():
    print("大模型自动评测程序启动（支持同一容器区分用户/AI消息）")
    print("==================================================")
    browser = None
    df = None
    try:
        # 步骤1：连接本地调试模式Edge浏览器
        print("\n步骤1：连接本地Edge浏览器...")
        edge_options = Options()
        edge_options.add_experimental_option("debuggerAddress", f"127.0.0.1:{DEBUG_PORT}")
        browser = webdriver.Edge(options=edge_options)
        browser.maximize_window()
        print("✓ 成功连接到本地Edge浏览器")

        # 步骤2：读取CSV文件
        print("\n步骤2：读取评测数据...")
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

        # 步骤3：确认AI聊天界面就绪
        print("\n步骤3：确认AI聊天界面就绪...")
        WebDriverWait(browser, WAIT_TIME).until(
            EC.element_to_be_clickable((By.XPATH, INPUT_XPATH))
        )
        print("✓ AI聊天界面已就绪")

        # 步骤4：循环处理问题
        print("\n步骤4：开始自动处理问题...")
        success_count = 0
        fail_count = 0

        for index in range(START_INDEX, total_questions):
            question = df.loc[index, "Question"]
            if pd.isna(question) or str(question).strip() == "":
                print(f"\n【{index+1}/{total_questions}】问题为空，跳过")
                fail_count += 1
                continue

            retry_success = False
            for retry in range(RETRY_COUNT + 1):
                try:
                    print(f"\n【{index+1}/{total_questions}】正在处理问题（第{retry+1}次尝试）：{str(question)[:50]}...")

                    # 定位并清空输入框
                    input_box = WebDriverWait(browser, WAIT_TIME).until(
                        EC.element_to_be_clickable((By.XPATH, INPUT_XPATH))
                    )
                    time.sleep(1)
                    input_box.clear()
                    time.sleep(1)

                    # 输入问题（新逻辑：支持换行）
                    question_lines = str(question).split('\n')  # 拆分多行
                    for i, line in enumerate(question_lines):
                        input_box.send_keys(line)
                        if i != len(question_lines) - 1:
                            input_box.send_keys(Keys.SHIFT, Keys.ENTER)  # Shift+Enter换行
                            time.sleep(0.5)
                    print("✓ 问题输入成功（含换行）")
                    time.sleep(2)

                    # 点击提交按钮
                    submit_btn = WebDriverWait(browser, WAIT_TIME).until(
                        EC.element_to_be_clickable((By.XPATH, SUBMIT_XPATH))
                    )
                    submit_btn.click()
                    print("✓ 提交问题成功，等待AI回答...")
                    time.sleep(3)

                    # 核心改进：调用自定义函数获取最新AI回答
                    ai_answer = get_latest_ai_answer(browser)

                    # 写入回答
                    df.loc[index, "Model_Answer"] = ai_answer
                    success_count += 1
                    retry_success = True
                    break

                except Exception as e:
                    if retry < RETRY_COUNT:
                        print(f"✗ 第{retry+1}次处理失败，2秒后重试：{str(e)}")
                        time.sleep(2)
                    else:
                        print(f"✗ 处理失败（已重试{RETRY_COUNT}次）：{str(e)}")
                        fail_count += 1
                        traceback.print_exc()

            # 自动保存
            if (index + 1) % SAVE_INTERVAL == 0 and df is not None:
                save_csv_safely(df, CSV_FILE)

        # 最终保存
        print("\n步骤5：所有问题处理完毕，最终保存...")
        if df is not None:
            save_csv_safely(df, CSV_FILE)

        # 统计信息
        print("\n==================================================")
        print(f"评测完成！总问题数：{total_questions}")
        print(f"成功：{success_count} 个，失败：{fail_count} 个")
        if total_questions > 0:
            print(f"成功率：{success_count / total_questions * 100:.2f}%")
        print("==================================================")

    except Exception as e:
        print(f"\n✗ 程序出错：{str(e)}")
        traceback.print_exc()
        if df is not None:
            try:
                save_csv_safely(df, CSV_FILE)
            except Exception as save_e:
                print(f"✗ 出错后保存失败：{str(save_e)}")
    finally:
        if browser is not None:
            print("\n提示：保留本地Edge浏览器窗口（可手动关闭）")

if __name__ == "__main__":
    main()