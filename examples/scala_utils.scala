package com.company.etl

import scala.collection.JavaConverters._
import scala.collection.mutable.HashMap
import org.apache.log4j.Logger
import org.apache.log4j.Level

import org.apache.spark.sql.{SparkSession, DataFrame, Row}
import org.apache.spark.sql.functions._
import org.apache.spark.rdd.RDD

/**
 * Legacy Scala utilities for ETL pipeline — DBR 12.2
 * Contains patterns incompatible with DBR 18 / Scala 2.13 / Spark 4.0
 */
object ETLUtils {

  private val logger = Logger.getLogger(getClass)

  // JavaConverters (deprecated in 2.13)
  def convertJavaList[T](javaList: java.util.List[T]): List[T] = {
    javaList.asScala.toList
  }

  def convertToJavaMap[K, V](scalaMap: Map[K, V]): java.util.Map[K, V] = {
    scalaMap.asJava
  }

  // HashMap ordering assumption (unreliable in 2.13)
  def getFirstConfig(configs: HashMap[String, String]): (String, String) = {
    configs.head  // Ordering differs in Scala 2.13!
  }

  def configsAsList(configs: HashMap[String, String]): List[(String, String)] = {
    configs.toList  // Order not guaranteed in 2.13
  }

  // to[Collection] syntax (changed in 2.13)
  def convertTypes(data: Seq[Int]): Vector[Int] = {
    data.to[Vector]
  }

  def toSetConvert(data: Seq[String]): Set[String] = {
    data.to[Set]
  }

  // RDD operations
  def qualityCheck(spark: SparkSession, df: DataFrame): Long = {
    val rdd: RDD[Row] = df.rdd
    rdd.filter(row => row.isNullAt(0)).count()
  }

  def parallelProcess(spark: SparkSession, data: Seq[String]): DataFrame = {
    val rdd = spark.sparkContext.parallelize(data)
    rdd.map(s => (s, s.length)).toDF("value", "length")
  }

  // log4j 1.x API usage
  def setLogLevel(level: String): Unit = {
    Logger.getRootLogger.setLevel(Level.toLevel(level))
    logger.info(s"Log level set to $level")
  }

  def logMetrics(metrics: Map[String, Double]): Unit = {
    val metricLogger = Logger.getLogger("com.company.metrics")
    metrics.foreach { case (k, v) =>
      metricLogger.info(s"METRIC: $k = $v")
    }
  }
}
